import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from router.clients import ModelUnavailable
from router.gemini import GeminiModel
from tests.test_safety import COMPLAINT, GOOD, service


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr("router.gemini.time.sleep", lambda _: None)
    return GeminiModel()


def answer(text):
    r = MagicMock()
    r.__enter__.return_value.read.return_value = json.dumps({"steps": [
        {"type": "thought", "signature": "x"},
        {"type": "model_output", "content": [{"type": "text", "text": text}]}]}).encode()
    return r


def http_error(code):
    return urllib.error.HTTPError("url", code, "error", {}, io.BytesIO(b""))


def test_good_reply_and_no_pii_in_request(model):
    with patch("urllib.request.urlopen", return_value=answer(json.dumps(GOOD))) as call:
        result = service(foundation_model=model)[0].handle(COMPLAINT)
    assert result["reply_source"] == "foundation_model"
    request = call.call_args.args[0]
    body = request.data.decode()
    assert json.loads(body)["store"] is False
    assert "test-key" not in request.full_url and "test-key" not in body
    for value in ("Nimal", "Perera", "199012345678", "077 123 4567", "nimal.p@example.com"):
        assert value not in body


def test_rate_limit_is_retried_once(model):
    with patch("urllib.request.urlopen", side_effect=[http_error(429), answer("ok")]):
        assert model.generate("text", "billing") == "ok"


@pytest.mark.parametrize("error", [http_error(429), http_error(403), TimeoutError(), urllib.error.URLError("x")])
def test_failures_use_the_template(model, error):
    with patch("urllib.request.urlopen", side_effect=error):
        with pytest.raises(ModelUnavailable):
            model.generate("text", "billing")
        result = service(foundation_model=model)[0].handle(COMPLAINT)
    assert result["team"] == "billing" and result["reply_source"] == "template"
