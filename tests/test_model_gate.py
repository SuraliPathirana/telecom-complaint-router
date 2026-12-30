"""Local failure test: a weak model must never reach the registry."""
import json
from unittest.mock import Mock

import pytest

from infra.pipeline import definition
from router import gate
from router.evaluate import evaluate
from router.preprocess import read_rows, split
from router.redaction import redact
from router.settings import ROOT
from router.train import train


@pytest.fixture(scope="module")
def data():
    rows = read_rows(ROOT / "data" / "complaints.csv")
    for r in rows:
        r["text"] = redact(r["text"], {"name": r["customer_name"]})
    return split(rows)


def test_no_phrase_is_in_both_splits(data):
    train_rows, test_rows = data
    assert not {r["group"] for r in train_rows} & {r["group"] for r in test_rows}


def test_good_model_is_registered(data):
    register = Mock()
    assert gate.register_if_passed(evaluate(train(data[0]), data[1]), register) == []
    register.assert_called_once()


def test_shuffled_labels_are_rejected(data):
    register = Mock()
    metrics = evaluate(train(data[0], label_noise=1.0), data[1])
    reasons = gate.register_if_passed(metrics, register)
    print("\nREJECTED:", *reasons, sep="\n  ")
    assert len(reasons) == 3
    register.assert_not_called()


@pytest.mark.parametrize("change", [
    {"macro_f1": 0.84}, {"fraud_recall": 0.89}, {"min_class_recall": 0.74},
    {"regression": 0.02}, {"macro_f1": None}, {"macro_f1": float("nan")}])
def test_each_rule_blocks_on_its_own(change):
    good = {"macro_f1": 0.95, "fraud_recall": 0.95, "min_class_recall": 0.95, "regression": 0.0}
    assert gate.check(good) == []
    register = Mock()
    assert gate.register_if_passed({**good, **change}, register)
    register.assert_not_called()


def test_cloud_pipeline_uses_the_same_gate():
    d = json.loads(json.dumps(definition("bucket", "role", "s3://bucket/code")))
    defaults = {p["Name"]: p["DefaultValue"] for p in d["Parameters"]}
    assert defaults["MinMacroF1"] == gate.THRESHOLDS["macro_f1"]
    assert defaults["MinFraudRecall"] == gate.THRESHOLDS["fraud_recall"]
    assert defaults["MinClassRecall"] == gate.THRESHOLDS["min_class_recall"]
    assert defaults["MaxRegression"] == gate.MAX_REGRESSION
    step = d["Steps"][-1]["Arguments"]
    assert len(step["Conditions"]) == 4
    assert [x["Type"] for x in step["IfSteps"]] == ["RegisterModel"]
    assert step["IfSteps"][0]["Arguments"]["ModelApprovalStatus"] == "PendingManualApproval"
    assert [x["Type"] for x in step["ElseSteps"]] == ["Fail"]
