"""Evidence for authenticated inference: unsigned call, signed call and live version."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import boto3

from scripts.deploy import live_package
from router import settings as s
from router.clients import Classifier


def main() -> None:
    text = "I was charged twice for the same package on my bill."
    url = f"https://runtime.sagemaker.{s.REGION}.amazonaws.com/endpoints/{s.ENDPOINT_NAME}/invocations"
    request = urllib.request.Request(url, data=json.dumps({"text": text}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            raise SystemExit(f"PROBLEM: the unsigned call was accepted ({r.status})")
    except urllib.error.HTTPError as e:
        if e.code not in (401, 403):
            raise SystemExit(f"PROBLEM: expected 403, got {e.code}")
        print(f"1. Unsigned call rejected: HTTP {e.code}")
    print("2. Signed call accepted:", json.dumps(Classifier().predict(text)))
    sm = boto3.client("sagemaker", region_name=s.REGION)
    arn = live_package(sm)
    status = sm.describe_model_package(ModelPackageName=arn)["ModelApprovalStatus"]
    print(f"3. Live model: {arn.split('/', 1)[1]}  status: {status}")


if __name__ == "__main__":
    main()
