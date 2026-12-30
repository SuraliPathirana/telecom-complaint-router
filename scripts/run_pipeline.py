"""Upload code and data, update the pipeline, start a run and wait for the result.

python -m scripts.run_pipeline --name v1 --c 4.0
python -m scripts.run_pipeline --name v2
python -m scripts.run_pipeline --name reject-fraud --fraud-weight 1.0 --c 4.0
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time

import boto3
from botocore.exceptions import ClientError

from infra.pipeline import definition
from router import settings as s


def upload(s3, bucket: str) -> str:
    files = sorted((s.ROOT / "router").glob("*.py"))
    digest = hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]
    for f in files:
        s3.upload_file(str(f), bucket, f"code/{digest}/router/{f.name}")
    s3.upload_file(str(s.ROOT / "data" / "complaints.csv"), bucket, "data/complaints.csv")
    return f"s3://{bucket}/code/{digest}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True, help="display name of this run")
    p.add_argument("--c", default="2.0")
    p.add_argument("--fraud-weight", default="2.0")
    p.add_argument("--label-noise", default="0.0")
    a = p.parse_args()
    cfg = s.load_local_config()
    session = boto3.Session(region_name=s.REGION)
    sm = session.client("sagemaker")
    code = upload(session.client("s3"), cfg["bucket"])
    body = dict(PipelineName=s.PIPELINE_NAME, RoleArn=cfg["sagemaker_role_arn"],
                PipelineDefinition=json.dumps(definition(cfg["bucket"], cfg["sagemaker_role_arn"], code)))
    if any(x["PipelineName"] == s.PIPELINE_NAME
           for x in sm.list_pipelines(PipelineNamePrefix=s.PIPELINE_NAME)["PipelineSummaries"]):
        sm.update_pipeline(**body)
    else:
        sm.create_pipeline(**body)
    params = {"RegularisationC": a.c, "FraudWeight": a.fraud_weight, "LabelNoise": a.label_noise}
    arn = sm.start_pipeline_execution(
        PipelineName=s.PIPELINE_NAME, PipelineExecutionDisplayName=a.name,
        PipelineParameters=[{"Name": k, "Value": v} for k, v in params.items()])["PipelineExecutionArn"]
    print("Started run", a.name, params)
    seen = {}
    while True:
        state = sm.describe_pipeline_execution(PipelineExecutionArn=arn)
        for step in reversed(sm.list_pipeline_execution_steps(PipelineExecutionArn=arn)["PipelineExecutionSteps"]):
            if seen.get(step["StepName"]) != step["StepStatus"]:
                seen[step["StepName"]] = step["StepStatus"]
                print(f"  {step['StepName']:<16}{step['StepStatus']}  {step.get('FailureReason', '')}", flush=True)
        if state["PipelineExecutionStatus"] in ("Succeeded", "Failed", "Stopped"):
            print("Result:", state["PipelineExecutionStatus"])
            break
        time.sleep(15)
    # Show the gate decision that is stored with the run.
    key = f"runs/{arn.rsplit('/', 1)[1]}/evaluation/evaluation.json"
    try:
        report = json.loads(session.client("s3").get_object(Bucket=cfg["bucket"], Key=key)["Body"].read())
    except ClientError:
        print("No evaluation report was produced")
        return
    m = report["metrics"]
    print({k: m[k] for k in ("macro_f1", "fraud_recall", "min_class_recall", "approved_macro_f1", "regression")})
    print("Gate:", "PASSED" if not report["gate_failures"] else f"REJECTED {report['gate_failures']}")


if __name__ == "__main__":
    main()
