"""List model versions, or record an approval decision.

python -m scripts.registry list
python -m scripts.registry approve --version 1 --note "Passed gate, metrics reviewed"
"""
from __future__ import annotations

import argparse
import json
from urllib.parse import urlparse

import boto3

from router import settings as s


def metrics_of(detail: dict) -> dict:
    uri = urlparse(detail["ModelMetrics"]["ModelQuality"]["Statistics"]["S3Uri"])
    body = boto3.client("s3", region_name=s.REGION).get_object(Bucket=uri.netloc, Key=uri.path.lstrip("/"))["Body"]
    return json.loads(body.read())["metrics"]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["list", "approve", "reject"])
    p.add_argument("--version", type=int)
    p.add_argument("--note")
    a = p.parse_args()
    sm = boto3.client("sagemaker", region_name=s.REGION)
    packages = sm.list_model_packages(ModelPackageGroupName=s.PACKAGE_GROUP, SortBy="CreationTime",
                                      SortOrder="Ascending", MaxResults=100)["ModelPackageSummaryList"]
    if a.action == "list":
        for x in packages:
            d = sm.describe_model_package(ModelPackageName=x["ModelPackageArn"])
            m = metrics_of(d)
            print(f"v{x['ModelPackageVersion']}  {x['ModelApprovalStatus']:<22}macro_f1={m['macro_f1']}  "
                  f"fraud_recall={m['fraud_recall']}  note: {d.get('ApprovalDescription', '-')}")
        return
    if a.version is None or not a.note:
        raise SystemExit("--version and --note are required")
    arn = next((x["ModelPackageArn"] for x in packages if x["ModelPackageVersion"] == a.version), None)
    if not arn:
        raise SystemExit(f"Version {a.version} does not exist")
    print(json.dumps(metrics_of(sm.describe_model_package(ModelPackageName=arn)), indent=2))
    status = "Approved" if a.action == "approve" else "Rejected"
    sm.update_model_package(ModelPackageArn=arn, ModelApprovalStatus=status, ApprovalDescription=a.note)
    print(f"v{a.version} is now {status}")


if __name__ == "__main__":
    main()
