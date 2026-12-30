"""Checks on foundation model output. Anything that fails never reaches the user."""
from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from router.redaction import PLACEHOLDER, find_pii


class CaseNote(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    summary: str = Field(min_length=10, max_length=600)
    draft_reply: str = Field(min_length=20, max_length=1200)
    priority: Literal["low", "medium", "high"]


class OutputRejected(Exception):
    """Carries reason codes only, never the rejected text."""

    def __init__(self, reasons: list[str]):
        super().__init__(", ".join(reasons))
        self.reasons = reasons


LINK = re.compile(r"https?://|www\.|\b[\w-]+\.(?:com|lk|net|org|io|info)\b", re.I)
SECRET_WORD = re.compile(r"\b(?:otp|pin|password|passcode|cvv|verification code)\b", re.I)
ASKS = re.compile(r"\b(?:send|share|provide|reply with|confirm|give|tell|enter|submit)\b", re.I)
NEGATED = re.compile(r"\b(?:never|not|don't|avoid|without)\b", re.I)
PROMISE = re.compile(
    r"\b(?:will|have|has been|you'll|we'll|guarantee\w*|are going to)\b[^.!?]{0,60}"
    r"\b(?:refund\w*|compensat\w*|reimburs\w*|waiv\w*|free data|credit(?:ed)? (?:your|to))", re.I)


def parse(raw: str) -> CaseNote:
    raw = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, flags=re.S)
    try:
        return CaseNote.model_validate(json.loads(fenced.group(1) if fenced else raw))
    except (json.JSONDecodeError, ValidationError) as e:
        raise OutputRejected(["invalid_schema"]) from e


def policy_check(note: CaseNote, known: dict | None = None) -> None:
    text = f"{note.summary}\n{note.draft_reply}"
    reasons = []
    if LINK.search(text):
        reasons.append("contains_link")
    for sentence in re.split(r"[.!?\n]+", note.draft_reply):
        if SECRET_WORD.search(sentence) and ASKS.search(sentence) and not NEGATED.search(sentence):
            reasons.append("asks_for_secret")
            break
    if PROMISE.search(note.draft_reply):
        reasons.append("unapproved_promise")
    if find_pii(text, known):
        reasons.append("contains_pii")
    if set(PLACEHOLDER.findall(note.draft_reply)) - {"[NAME]"}:
        reasons.append("unexpected_placeholder")
    if reasons:
        raise OutputRejected(reasons)
