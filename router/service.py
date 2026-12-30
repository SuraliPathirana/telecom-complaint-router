"""The complaint workflow. Every failure ends in a safe result for the agent."""
from __future__ import annotations

import json
import logging
import re
import uuid

from botocore.exceptions import BotoCoreError, ClientError

from router import settings
from router.clients import GuardrailBlocked, ModelUnavailable
from router.redaction import find_pii, redact
from router.safety import CaseNote, OutputRejected, parse, policy_check

log = logging.getLogger("router")
AWS_ERRORS = (BotoCoreError, ClientError)
MANUAL = "manual_triage"
TEMPLATE = ("Dear [NAME],\n\nThank you for contacting us. We have received your complaint and our team "
            "will review it. We will contact you with an update.\n\nCustomer Care Team")


class ComplaintRouter:
    def __init__(self, classifier, foundation_model, guardrail):
        self.classifier, self.fm, self.guardrail = classifier, foundation_model, guardrail

    def handle(self, complaint: dict) -> dict:
        known = {k: complaint.get(k, "") for k in ("name", "nic", "phone", "email")}
        clean = redact(complaint["text"], known)
        result = {"request_id": str(uuid.uuid4()), "team": MANUAL, "suggested_team": None, "confidence": None,
                  "summary": None, "draft_reply": None, "priority": "medium",
                  "reply_source": "template", "notes": [], "redacted_text": clean}

        try:
            prediction = self.classifier.predict(clean)
            if prediction["team"] not in settings.TEAMS:
                raise ValueError("unknown team")
            result["suggested_team"] = prediction["team"]
            result["confidence"] = float(prediction["confidence"])
            if result["confidence"] >= settings.MIN_CONFIDENCE:
                result["team"] = prediction["team"]
            else:
                result["notes"].append("low_confidence")
        except AWS_ERRORS + (ValueError, KeyError, TypeError) as e:
            result["notes"].append(f"classifier_unavailable:{type(e).__name__}")

        # No team means no context for a reply, so the foundation model is skipped.
        note = self._case_note(clean, known, result) if result["suggested_team"] else None
        if note:
            result.update(summary=note.summary, draft_reply=note.draft_reply,
                          priority=note.priority, reply_source="foundation_model")
        else:
            result.update(summary="No generated summary. Please read the complaint.", draft_reply=TEMPLATE)
        if result["suggested_team"] == "fraud":
            result["priority"] = "high"  # fixed business rule, not left to the model
        # The real name is added back only here, inside the application.
        name = known["name"].strip() or "Customer"
        result["draft_reply"] = result["draft_reply"].replace("[NAME]", name)

        # Audit record: no complaint text and no PII.
        log.info(json.dumps({k: result[k] for k in
                             ("request_id", "team", "suggested_team", "confidence", "priority", "reply_source", "notes")}))
        return result

    def _case_note(self, clean: str, known: dict, result: dict) -> CaseNote | None:
        try:
            safe_text = self.guardrail.apply(clean, "INPUT")
        except GuardrailBlocked:
            result["notes"].append("input_blocked_by_guardrail")
            return None
        except AWS_ERRORS as e:
            result["notes"].append(f"guardrail_unavailable:{type(e).__name__}")
            return None
        if find_pii(safe_text, known):  # last check before the model call
            result["notes"].append("pii_check_failed")
            return None

        feedback = ""
        for _ in range(2):  # first try plus one repair
            try:
                raw = self.fm.generate(safe_text, result["suggested_team"], feedback)
            except AWS_ERRORS + (ModelUnavailable,) as e:
                reason = str(e) if isinstance(e, ModelUnavailable) else type(e).__name__
                result["notes"].append(f"foundation_model_unavailable:{reason}")
                return None
            try:
                note = parse(raw)
                # The guardrail marks masked names as {NAME}; use one placeholder style.
                note.draft_reply = re.sub(r"\{NAME\}", "[NAME]", note.draft_reply)
                policy_check(note, known)
                # Send the text without our own placeholder; the result is pass or block.
                checked = f"{note.summary}\n{note.draft_reply}".replace("[NAME]", "Customer")
                if self.guardrail.apply(checked, "OUTPUT") != checked:
                    raise GuardrailBlocked("OUTPUT")
                return note
            except OutputRejected as e:
                feedback = ", ".join(e.reasons)
                result["notes"].append(f"output_rejected:{feedback}")
            except GuardrailBlocked:
                feedback = "blocked_by_guardrail"
                result["notes"].append("output_blocked_by_guardrail")
            except AWS_ERRORS as e:
                result["notes"].append(f"guardrail_unavailable:{type(e).__name__}")
                return None
        return None
