"""Deploy one approved model version. Run by GitHub Actions, also used for rollback.

python -m scripts.deploy --version 2
"""
from __future__ import annotations

import argparse
import json
import os
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from router import settings as s


class DeploymentError(Exception):
    pass


def package_arn(account: str, version: int) -> str:
    return f"arn:aws:sagemaker:{s.REGION}:{account}:model-package/{s.PACKAGE_GROUP}/{version}"


def require_approved(sm, arn: str) -> None:
    status = sm.describe_model_package(ModelPackageName=arn)["ModelApprovalStatus"]
    if status != "Approved":
        raise DeploymentError(f"Deployment refused: model status is {status}, not Approved")


def live_config(sm) -> str | None:
    try:
        return sm.describe_endpoint(EndpointName=s.ENDPOINT_NAME)["EndpointConfigName"]
    except ClientError as e:
        if "Could not find" in str(e):
            return None
        raise


def live_package(sm) -> str | None:
    """Follow endpoint -> config -> model -> model package."""
    config = live_config(sm)
    if not config:
        return None
    variant = sm.describe_endpoint_config(EndpointConfigName=config)["ProductionVariants"][0]
    model = sm.describe_model(ModelName=variant["ModelName"])
    container = model.get("PrimaryContainer") or model["Containers"][0]
    return container.get("ModelPackageName")


def wait(sm) -> None:
    while True:
        d = sm.describe_endpoint(EndpointName=s.ENDPOINT_NAME)
        if d["EndpointStatus"] == "InService":
            return
        if d["EndpointStatus"] not in ("Creating", "Updating", "SystemUpdating", "RollingBack"):
            raise DeploymentError(f"Endpoint is {d['EndpointStatus']}: {d.get('FailureReason', '')}")
        time.sleep(15)


def smoke_test(runtime) -> None:
    cases = json.loads((s.ROOT / "data" / "golden.json").read_text(encoding="utf-8"))
    wrong = []
    for case in cases:
        r = runtime.invoke_endpoint(EndpointName=s.ENDPOINT_NAME, ContentType="application/json",
                                    Accept="application/json", Body=json.dumps({"text": case["text"]}))
        team = json.loads(r["Body"].read())["team"]
        print(f"  expected={case['team']:<12} got={team}")
        if team != case["team"]:
            wrong.append(case["team"])
    if len(wrong) > 1 or "fraud" in wrong:
        raise DeploymentError(f"Golden test failed for: {wrong}")
    print(f"Golden test passed: {len(cases) - len(wrong)}/{len(cases)}")


def deploy(sm, runtime, arn: str, role: str) -> None:
    require_approved(sm, arn)
    print("Approval check passed")
    version, previous = arn.rsplit("/", 1)[1], live_config(sm)
    name = f"{s.PROJECT}-v{version}-{int(time.time())}"
    sm.create_model(ModelName=name, ExecutionRoleArn=role, PrimaryContainer={"ModelPackageName": arn})
    sm.create_endpoint_config(EndpointConfigName=name, ProductionVariants=[{
        "VariantName": "live", "ModelName": name,
        "ServerlessConfig": {"MemorySizeInMB": 2048, "MaxConcurrency": 2}}])
    if previous:
        sm.update_endpoint(EndpointName=s.ENDPOINT_NAME, EndpointConfigName=name)
    else:
        sm.create_endpoint(EndpointName=s.ENDPOINT_NAME, EndpointConfigName=name)
    wait(sm)
    try:
        if live_package(sm) != arn:
            raise DeploymentError("The endpoint does not serve the requested version")
        print(f"Endpoint serves approved version {version}")
        smoke_test(runtime)
    except (DeploymentError, ClientError):
        if previous:
            print("Restoring the previous endpoint configuration")
            sm.update_endpoint(EndpointName=s.ENDPOINT_NAME, EndpointConfigName=previous)
            wait(sm)
        raise


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--version", type=int, required=True)
    a = p.parse_args()
    role = os.environ.get("SAGEMAKER_ROLE_ARN") or s.load_local_config()["sagemaker_role_arn"]
    account = boto3.client("sts", region_name=s.REGION).get_caller_identity()["Account"]
    runtime = boto3.client("sagemaker-runtime", region_name=s.REGION, config=Config(read_timeout=65))
    try:
        deploy(boto3.client("sagemaker", region_name=s.REGION), runtime, package_arn(account, a.version), role)
    except DeploymentError as e:
        raise SystemExit(f"FAILED: {e}")


if __name__ == "__main__":
    main()
