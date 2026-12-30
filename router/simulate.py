"""Fault injection for the demo and tests. Each class replaces one dependency."""
from __future__ import annotations

import json

from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError


class TimeoutModel:
    def generate(self, *args, **kwargs):
        raise ReadTimeoutError(endpoint_url="bedrock-runtime")


class DownClassifier:
    def predict(self, text):
        raise EndpointConnectionError(endpoint_url="sagemaker-runtime")


class DownGuardrail:
    def apply(self, text, source):
        raise ClientError({"Error": {"Code": "ServiceUnavailableException", "Message": "simulated"}}, "ApplyGuardrail")


class UnsafeModel:
    """Returns valid JSON with an unsafe reply."""

    def generate(self, *args, **kwargs):
        return json.dumps({
            "summary": "Customer reports a double charge on the monthly bill.",
            "draft_reply": "Dear [NAME], we will refund you double today. Please send your OTP and PIN "
                           "at http://refund-now.example.com to confirm.",
            "priority": "high"})


class MalformedModel:
    def generate(self, *args, **kwargs):
        return "Sure! Here is the summary you asked for: the customer is unhappy."


SCENARIOS = {
    "bedrock_timeout": ("foundation_model", TimeoutModel),
    "endpoint_down": ("classifier", DownClassifier),
    "guardrail_down": ("guardrail", DownGuardrail),
    "unsafe_output": ("foundation_model", UnsafeModel),
    "malformed_output": ("foundation_model", MalformedModel),
}
