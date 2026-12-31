"""Google Gemini API client. Used because the new AWS account has no usable Bedrock tokens.

Same interface as clients.FoundationModel, so redaction, validation and the guardrail
do not change. The key is read from the GEMINI_API_KEY environment variable only.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from router.clients import SYSTEM_PROMPT, ModelUnavailable, build_prompt

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


class GeminiModel:
    def __init__(self, model_id: str | None = None, timeout: float = 40):
        self.model_id = model_id or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.timeout = timeout
        self.key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not self.key:
            raise SystemExit("GEMINI_API_KEY is not set")

    def generate(self, text: str, team: str, feedback: str = "") -> str:
        body = {"model": self.model_id, "system_instruction": SYSTEM_PROMPT,
                "input": build_prompt(text, team, feedback),
                "store": False,  # do not keep the interaction on the server
                "generation_config": {"max_output_tokens": 2000, "thinking_level": "low"}}
        # The key goes in a header, never in the URL, so it cannot end up in logs.
        request = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
            "Content-Type": "application/json", "x-goog-api-key": self.key})
        for attempt in range(2):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as r:
                    data = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 503) and attempt == 0:
                    time.sleep(3)
                    continue
                raise ModelUnavailable(f"HTTP {e.code}") from None
            except (OSError, ValueError) as e:  # no network, timeout or unreadable answer
                raise ModelUnavailable(type(e).__name__) from None
        return "".join(part.get("text", "") for step in data.get("steps", []) if step.get("type") == "model_output"
                       for part in step.get("content", []) if part.get("type") == "text")
