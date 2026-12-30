"""Delete everything this project created. Run only after the evidence is saved.

python -m infra.teardown --yes
"""
from __future__ import annotations

import argparse

import boto3
from botocore.exceptions import ClientError

from router import settings as s


def attempt(label, call, **kwargs):
    try:
        call(**kwargs)
        print("deleted", label)
    except ClientError as e:
        print("skipped", label, "-", e.response["Error"]["Code"])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--yes", action="store_true", required=True, help="confirm permanent deletion")
    p.parse_args()
    cfg = s.load_local_config()
    session = boto3.Session(region_name=s.REGION)
    sm, iam = session.client("sagemaker"), session.client("iam")
    account = session.client("sts").get_caller_identity()["Account"]
    attempt("endpoint", sm.delete_endpoint, EndpointName=s.ENDPOINT_NAME)
    for c in sm.list_endpoint_configs(NameContains=f"{s.PROJECT}-v", MaxResults=100)["EndpointConfigs"]:
        attempt(c["EndpointConfigName"], sm.delete_endpoint_config, EndpointConfigName=c["EndpointConfigName"])
    for m in sm.list_models(NameContains=f"{s.PROJECT}-v", MaxResults=100)["Models"]:
        attempt(m["ModelName"], sm.delete_model, ModelName=m["ModelName"])
    attempt("pipeline", sm.delete_pipeline, PipelineName=s.PIPELINE_NAME)
    for x in sm.list_model_packages(ModelPackageGroupName=s.PACKAGE_GROUP, MaxResults=100)["ModelPackageSummaryList"]:
        attempt(f"model v{x['ModelPackageVersion']}", sm.delete_model_package, ModelPackageName=x["ModelPackageArn"])
    attempt("model group", sm.delete_model_package_group, ModelPackageGroupName=s.PACKAGE_GROUP)
    if cfg.get("guardrail_id"):
        attempt("guardrail", session.client("bedrock").delete_guardrail, guardrailIdentifier=cfg["guardrail_id"])
    bucket = session.resource("s3").Bucket(cfg["bucket"])
    attempt("bucket objects", bucket.objects.all().delete)
    attempt("bucket", bucket.delete)
    for role in (s.GITHUB_ROLE, s.SAGEMAKER_ROLE):
        attempt(f"{role} policy", iam.delete_role_policy, RoleName=role, PolicyName="project-access")
        attempt(role, iam.delete_role, RoleName=role)
    attempt("GitHub OIDC provider", iam.delete_open_id_connect_provider, OpenIDConnectProviderArn=(
        f"arn:aws:iam::{account}:oidc-provider/token.actions.githubusercontent.com"))


if __name__ == "__main__":
    main()
