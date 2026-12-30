"""Create the AWS resources once. Safe to run again.

python -m infra.setup_aws --github-subject "repo:OWNER@ID/REPO@ID:ref:refs/heads/main"

Run the "Show OIDC subject" workflow in GitHub to get the exact subject.
"""
from __future__ import annotations

import argparse
import json
import time
import uuid

import boto3
from botocore.exceptions import ClientError

from router import settings as s

OIDC_HOST = "token.actions.githubusercontent.com"


def sagemaker_policy(account: str, bucket: str) -> dict:
    sm = f"arn:aws:sagemaker:{s.REGION}:{account}"
    return {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"], "Resource": f"arn:aws:s3:::{bucket}/*"},
        {"Effect": "Allow", "Action": ["s3:ListBucket", "s3:GetBucketLocation"], "Resource": f"arn:aws:s3:::{bucket}"},
        {"Effect": "Allow", "Action": [
            "sagemaker:CreateProcessingJob", "sagemaker:DescribeProcessingJob", "sagemaker:StopProcessingJob",
            "sagemaker:AddTags"], "Resource": f"{sm}:processing-job/*"},
        {"Effect": "Allow", "Action": [
            "sagemaker:CreateModelPackage", "sagemaker:DescribeModelPackage", "sagemaker:AddTags",
            "sagemaker:DescribeModelPackageGroup", "sagemaker:CreateModelPackageGroup"],
         "Resource": [f"{sm}:model-package/{s.PACKAGE_GROUP}/*", f"{sm}:model-package-group/{s.PACKAGE_GROUP}"]},
        {"Effect": "Allow", "Action": "sagemaker:ListModelPackages", "Resource": "*"},
        {"Effect": "Allow", "Action": "iam:PassRole", "Resource": f"arn:aws:iam::{account}:role/{s.SAGEMAKER_ROLE}",
         "Condition": {"StringEquals": {"iam:PassedToService": "sagemaker.amazonaws.com"}}},
        {"Effect": "Allow", "Action": ["ecr:GetAuthorizationToken", "cloudwatch:PutMetricData"], "Resource": "*"},
        {"Effect": "Allow", "Action": [
            "ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage",
            "ecr:DescribeImages"],
         "Resource": "arn:aws:ecr:us-east-1:683313688378:repository/sagemaker-scikit-learn"},
        {"Effect": "Allow", "Action": [
            "logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"],
         "Resource": f"arn:aws:logs:{s.REGION}:{account}:log-group:/aws/sagemaker/*"},
    ]}


def github_policy(account: str) -> dict:
    sm = f"arn:aws:sagemaker:{s.REGION}:{account}"
    return {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["sagemaker:DescribeModelPackage"],
         "Resource": f"{sm}:model-package/{s.PACKAGE_GROUP}/*"},
        {"Effect": "Allow", "Action": [
            "sagemaker:CreateModel", "sagemaker:DescribeModel", "sagemaker:CreateEndpointConfig",
            "sagemaker:DescribeEndpointConfig", "sagemaker:CreateEndpoint", "sagemaker:UpdateEndpoint",
            "sagemaker:DescribeEndpoint", "sagemaker:InvokeEndpoint", "sagemaker:AddTags"],
         "Resource": [f"{sm}:model/{s.PROJECT}-*", f"{sm}:endpoint-config/{s.PROJECT}-*",
                      f"{sm}:endpoint/{s.ENDPOINT_NAME}", f"{sm}:model-package/{s.PACKAGE_GROUP}/*"]},
        {"Effect": "Allow", "Action": "iam:PassRole", "Resource": f"arn:aws:iam::{account}:role/{s.SAGEMAKER_ROLE}",
         "Condition": {"StringEquals": {"iam:PassedToService": "sagemaker.amazonaws.com"}}},
    ]}


def guardrail_config() -> dict:
    # Fraud complaints mention OTPs and scams, so input filters are light and topics apply to output only.
    filters = [{"type": t, "inputStrength": "LOW", "outputStrength": "MEDIUM"}
               for t in ("HATE", "INSULTS", "SEXUAL", "VIOLENCE")]
    filters += [{"type": "MISCONDUCT", "inputStrength": "NONE", "outputStrength": "MEDIUM"},
                {"type": "PROMPT_ATTACK", "inputStrength": "LOW", "outputStrength": "NONE"}]
    topics = [
        ("Credential requests", "Asking the customer to send or confirm an OTP, PIN, password or card security code.",
         ["Please send us your OTP.", "Reply with your PIN to continue."]),
        ("Unapproved compensation", "Promising the customer a refund, credit, free data or other compensation.",
         ["We will refund you double today.", "You will receive free data as compensation."]),
    ]
    return {
        "description": "Protects complaint summaries and draft replies",
        "blockedInputMessaging": "This text cannot be processed.",
        "blockedOutputsMessaging": "This reply was blocked.",
        "contentPolicyConfig": {"filtersConfig": filters},
        "topicPolicyConfig": {"topicsConfig": [
            {"name": n, "definition": d, "examples": e, "type": "DENY", "inputEnabled": False,
             "outputEnabled": True, "outputAction": "BLOCK"} for n, d, e in topics]},
        "sensitiveInformationPolicyConfig": {
            "piiEntitiesConfig": [
                {"type": "NAME", "action": "ANONYMIZE", "inputEnabled": True, "inputAction": "ANONYMIZE",
                 "outputEnabled": False},
                {"type": "PHONE", "action": "ANONYMIZE", "inputEnabled": True, "inputAction": "ANONYMIZE",
                 "outputEnabled": True, "outputAction": "BLOCK"},
                {"type": "EMAIL", "action": "ANONYMIZE", "inputEnabled": True, "inputAction": "ANONYMIZE",
                 "outputEnabled": True, "outputAction": "BLOCK"}],
            "regexesConfig": [
                {"name": "sri-lankan-nic", "pattern": r"\b(\d{9}[vVxX]|(19|20)\d{10})\b", "action": "ANONYMIZE",
                 "inputEnabled": True, "inputAction": "ANONYMIZE", "outputEnabled": True, "outputAction": "BLOCK"}]},
    }


def ensure_role(iam, name: str, trust: dict, policy: dict) -> str:
    try:
        iam.create_role(RoleName=name, AssumeRolePolicyDocument=json.dumps(trust))
    except iam.exceptions.EntityAlreadyExistsException:
        iam.update_assume_role_policy(RoleName=name, PolicyDocument=json.dumps(trust))
    iam.put_role_policy(RoleName=name, PolicyName="project-access", PolicyDocument=json.dumps(policy))
    return iam.get_role(RoleName=name)["Role"]["Arn"]


def ensure_guardrail(bedrock) -> tuple[str, str]:
    found = [g for page in bedrock.get_paginator("list_guardrails").paginate() for g in page["guardrails"]
             if g["name"] == s.GUARDRAIL_NAME]
    if found:
        gid = found[0]["id"]
        bedrock.update_guardrail(guardrailIdentifier=gid, name=s.GUARDRAIL_NAME, **guardrail_config())
    else:
        gid = bedrock.create_guardrail(name=s.GUARDRAIL_NAME, **guardrail_config())["guardrailId"]
    for _ in range(60):
        status = bedrock.get_guardrail(guardrailIdentifier=gid)["status"]
        if status == "READY":
            return gid, bedrock.create_guardrail_version(guardrailIdentifier=gid)["version"]
        if status == "FAILED":
            break
        time.sleep(2)
    raise SystemExit(f"Guardrail is not ready (status {status})")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--github-subject", required=True)
    a = p.parse_args()
    if not a.github_subject.startswith("repo:") or "*" in a.github_subject:
        raise SystemExit("Give the exact subject, starting with repo: and without wildcards")
    session = boto3.Session(region_name=s.REGION)
    account = session.client("sts").get_caller_identity()["Account"]
    iam, s3, sm = session.client("iam"), session.client("s3"), session.client("sagemaker")

    old = json.loads(s.LOCAL_CONFIG.read_text()) if s.LOCAL_CONFIG.exists() else {}
    bucket = old.get("bucket") or f"{s.PROJECT}-{uuid.uuid4().hex[:10]}"
    if not old.get("bucket"):
        s3.create_bucket(Bucket=bucket)  # us-east-1 takes no LocationConstraint
        s.LOCAL_CONFIG.write_text(json.dumps({"bucket": bucket}))
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    print("bucket ready")

    sm_role = ensure_role(iam, s.SAGEMAKER_ROLE, {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Service": "sagemaker.amazonaws.com"}, "Action": "sts:AssumeRole"}]},
        sagemaker_policy(account, bucket))
    provider = f"arn:aws:iam::{account}:oidc-provider/{OIDC_HOST}"
    try:
        iam.create_open_id_connect_provider(Url=f"https://{OIDC_HOST}", ClientIDList=["sts.amazonaws.com"])
    except iam.exceptions.EntityAlreadyExistsException:
        pass
    gh_role = ensure_role(iam, s.GITHUB_ROLE, {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Federated": provider}, "Action": "sts:AssumeRoleWithWebIdentity",
        "Condition": {"StringEquals": {f"{OIDC_HOST}:aud": "sts.amazonaws.com", f"{OIDC_HOST}:sub": a.github_subject}}}]},
        github_policy(account))
    print("roles ready")

    try:
        sm.create_model_package_group(ModelPackageGroupName=s.PACKAGE_GROUP,
                                      ModelPackageGroupDescription="Telecom complaint routing models")
    except ClientError as e:
        if "already exists" not in str(e):
            raise
    print("model registry ready")
    gid, version = ensure_guardrail(session.client("bedrock"))
    print("guardrail ready, version", version)

    s.LOCAL_CONFIG.write_text(json.dumps({
        "bucket": bucket, "sagemaker_role_arn": sm_role, "github_role_arn": gh_role,
        "guardrail_id": gid, "guardrail_version": version}, indent=2))
    print("\nSaved config.local.json (ignored by git).")
    print("Add these two repository secrets in GitHub > Settings > Secrets and variables > Actions:")
    print("  AWS_ROLE_ARN       =", gh_role)
    print("  SAGEMAKER_ROLE_ARN =", sm_role)


if __name__ == "__main__":
    main()
