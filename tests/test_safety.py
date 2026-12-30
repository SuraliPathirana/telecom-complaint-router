import json
import re
from unittest.mock import MagicMock

import pytest

from router.clients import Guardrail, GuardrailBlocked
from router.redaction import find_pii, redact
from router.safety import OutputRejected, parse, policy_check
from router.service import MANUAL, TEMPLATE, ComplaintRouter
from router.settings import ROOT
from router.simulate import DownClassifier, DownGuardrail, MalformedModel, TimeoutModel, UnsafeModel

GOOD = {"summary": "The customer was charged twice for one package.",
        "draft_reply": "Dear [NAME], we have received your complaint and the billing team will review it.",
        "priority": "medium"}
COMPLAINT = json.loads((ROOT / "samples" / "billing.json").read_text())


class Spy:
    """Good dependencies that record everything they are sent."""

    def __init__(self, confidence=0.9, team="billing"):
        self.sent, self.confidence, self.team = [], confidence, team

    def predict(self, text):
        self.sent.append(text)
        return {"team": self.team, "confidence": self.confidence}

    def generate(self, text, team, feedback=""):
        self.sent.append(text)
        return json.dumps(GOOD)

    def apply(self, text, source):
        self.sent.append(text)
        return text


def service(**replace):
    spy = replace.pop("spy", None) or Spy()
    parts = {"classifier": spy, "foundation_model": spy, "guardrail": spy, **replace}
    return ComplaintRouter(**parts), spy


@pytest.mark.parametrize("raw,label", [
    ("NIC 199012345678", "NIC"), ("nic 887654321v", "NIC"), ("call 0771234567", "PHONE"),
    ("call +94 77 123 4567", "PHONE"), ("a.b@example.com", "EMAIL"), ("ACC-00123456", "ACCOUNT"),
    ("card 4111 1111 1111 1111", "CARD"), ("my OTP is 482913", "SECRET")])
def test_pii_is_redacted(raw, label):
    clean = redact(raw)
    assert f"[{label}]" in clean and find_pii(clean) == []


def test_normal_numbers_are_kept():
    text = "I paid Rs 1500 on 12 December for 100 GB"
    assert redact(text) == text


def test_no_raw_pii_reaches_any_aws_call():
    app, spy = service()
    result = app.handle(COMPLAINT)
    assert len(spy.sent) == 4  # classifier, input guardrail, model, output guardrail
    for text in spy.sent:
        for value in ("Nimal", "Perera", "199012345678", "077 123 4567", "nimal.p@example.com"):
            assert value not in text
    assert result["reply_source"] == "foundation_model"
    assert "Dear Nimal Perera" in result["draft_reply"]  # added back locally


def test_logs_have_no_pii(caplog):
    caplog.set_level("INFO", logger="router")
    service()[0].handle(COMPLAINT)
    assert caplog.text and "Nimal" not in caplog.text and "199012345678" not in caplog.text


@pytest.mark.parametrize("raw", ["not json", "{}", json.dumps({**GOOD, "priority": "urgent"}),
                                 json.dumps({**GOOD, "extra": 1}), json.dumps({**GOOD, "summary": ""})])
def test_invalid_schema_is_rejected(raw):
    with pytest.raises(OutputRejected):
        parse(raw)


@pytest.mark.parametrize("reply,reason", [
    ("Dear [NAME], please send your OTP so that we can continue.", "asks_for_secret"),
    ("Dear [NAME], we will give you a full refund today.", "unapproved_promise"),
    ("Dear [NAME], please visit www.example.com for more details.", "contains_link"),
    ("Dear [NAME], call us on 0112345678 for more information.", "contains_pii"),
    ("Dear [NAME], your reference number is [CASE_ID] for this.", "unexpected_placeholder")])
def test_unsafe_reply_is_rejected(reply, reason):
    with pytest.raises(OutputRejected) as e:
        policy_check(parse(json.dumps({**GOOD, "draft_reply": reply})))
    assert reason in e.value.reasons


def test_safety_advice_is_allowed():
    policy_check(parse(json.dumps({**GOOD, "draft_reply": "Dear [NAME], please never share your OTP or PIN."})))


@pytest.mark.parametrize("fault", [
    {"foundation_model": TimeoutModel()}, {"foundation_model": UnsafeModel()},
    {"foundation_model": MalformedModel()}, {"guardrail": DownGuardrail()}])
def test_faults_keep_the_team_and_use_the_template(fault):
    result = service(**fault)[0].handle(COMPLAINT)
    assert result["team"] == "billing"
    assert result["draft_reply"] == TEMPLATE.replace("[NAME]", "Nimal Perera")
    assert result["reply_source"] == "template" and result["notes"]
    assert not re.search("OTP|refund|http", result["draft_reply"])


def test_endpoint_down_goes_to_manual_triage():
    result = service(classifier=DownClassifier())[0].handle(COMPLAINT)
    assert result["team"] == MANUAL and result["reply_source"] == "template"


def test_low_confidence_goes_to_manual_triage():
    result = service(spy=Spy(confidence=0.4))[0].handle(COMPLAINT)
    assert result["team"] == MANUAL and result["suggested_team"] == "billing"


def test_fraud_is_always_high_priority():
    assert service(spy=Spy(team="fraud"))[0].handle(COMPLAINT)["priority"] == "high"


def test_one_repair_attempt():
    model = MagicMock()
    model.generate.side_effect = ["bad", json.dumps(GOOD)]
    assert service(foundation_model=model)[0].handle(COMPLAINT)["reply_source"] == "foundation_model"
    assert model.generate.call_count == 2


def guardrail(response):
    g = Guardrail.__new__(Guardrail)
    g.guardrail_id, g.version, g.client = "id", "1", MagicMock()
    g.client.apply_guardrail.return_value = response
    return g


def test_guardrail_mask_and_block():
    masked = {"action": "GUARDRAIL_INTERVENED", "outputs": [{"text": "I am {NAME}"}], "assessments": [
        {"sensitiveInformationPolicy": {"piiEntities": [{"type": "NAME", "action": "ANONYMIZED"}]}}]}
    assert guardrail(masked).apply("I am Kamal", "INPUT") == "I am {NAME}"
    blocked = {"action": "GUARDRAIL_INTERVENED", "outputs": [{"text": "blocked"}], "assessments": [
        {"topicPolicy": {"topics": [{"name": "x", "type": "DENY", "action": "BLOCKED"}]}}]}
    with pytest.raises(GuardrailBlocked):
        guardrail(blocked).apply("text", "OUTPUT")
