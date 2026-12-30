"""Pipeline step 3: score the model on unseen phrases and compare with the approved one."""
from __future__ import annotations

import argparse
import json
import os
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import joblib
from sklearn.metrics import confusion_matrix, f1_score, recall_score

from router import gate
from router.preprocess import read_rows


def evaluate(model, rows: list[dict]) -> dict:
    truth = [r["team"] for r in rows]
    predicted = model.predict([r["text"] for r in rows])
    teams = sorted(set(truth))
    recalls = dict(zip(teams, recall_score(truth, predicted, labels=teams, average=None, zero_division=0)))
    return {
        "macro_f1": round(float(f1_score(truth, predicted, labels=teams, average="macro", zero_division=0)), 4),
        "fraud_recall": round(float(recalls["fraud"]), 4),
        "min_class_recall": round(float(min(recalls.values())), 4),
        "recall_by_team": {k: round(float(v), 4) for k, v in recalls.items()},
        "confusion_matrix": {"labels": teams, "rows": confusion_matrix(truth, predicted, labels=teams).tolist()},
        "test_rows": len(rows),
    }


def approved_macro_f1(group: str):
    """Macro F1 of the newest approved version, or None if there is none yet.

    AWS errors are not swallowed: if the comparison cannot be made, the step fails
    and nothing is registered.
    """
    import boto3

    sm, s3 = boto3.client("sagemaker"), boto3.client("s3")
    found = sm.list_model_packages(
        ModelPackageGroupName=group, ModelApprovalStatus="Approved",
        SortBy="CreationTime", SortOrder="Descending", MaxResults=1,
    )["ModelPackageSummaryList"]
    if not found:
        return None
    detail = sm.describe_model_package(ModelPackageName=found[0]["ModelPackageArn"])
    uri = urlparse(detail["ModelMetrics"]["ModelQuality"]["Statistics"]["S3Uri"])
    body = s3.get_object(Bucket=uri.netloc, Key=uri.path.lstrip("/"))["Body"].read()
    return json.loads(body)["metrics"]["macro_f1"]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="/opt/ml/processing/input/model/model.tar.gz")
    p.add_argument("--data", default="/opt/ml/processing/input/data")
    p.add_argument("--output", default="/opt/ml/processing/evaluation")
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(a.model) as tar:
            data = tar.extractfile("model.joblib").read()
        Path(tmp, "model.joblib").write_bytes(data)
        model = joblib.load(f"{tmp}/model.joblib")
    metrics = evaluate(model, read_rows(f"{a.data}/test.csv"))
    group = os.environ.get("MODEL_PACKAGE_GROUP")
    champion = approved_macro_f1(group) if group else None
    metrics["approved_macro_f1"] = champion
    metrics["regression"] = 0.0 if champion is None else round(champion - metrics["macro_f1"], 4)
    report = {"metrics": metrics, "gate_failures": gate.check(metrics)}
    Path(a.output).mkdir(parents=True, exist_ok=True)
    Path(a.output, "evaluation.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
