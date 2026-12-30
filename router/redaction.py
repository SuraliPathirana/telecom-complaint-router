"""Local PII redaction. Runs before any text leaves the application."""
from __future__ import annotations

import re

PATTERNS = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    # Sri Lankan NIC: 9 digits + V/X (old) or 12 digits starting 19/20 (new)
    ("NIC", re.compile(r"(?<!\d)(?:\d{9}\s?[vVxX]\b|(?:19|20)\d{10}(?!\d))")),
    ("CARD", re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+94|0094|94|0)[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{4}(?!\d)")),
    ("ACCOUNT", re.compile(r"\bACC-?\d{5,12}\b", re.I)),
]
SECRET = re.compile(r"(\b(?:otp|pin|password|passcode|code)\b(?:\s+(?:is|was|number))?\s*[:=]?\s*)(\d{4,8})\b", re.I)
PLACEHOLDER = re.compile(r"\[[A-Z_]+\]")


def _known_values(known: dict | None) -> list[tuple[str, str]]:
    """Values typed into the form, longest first, so names in the text are caught too."""
    pairs = []
    for key, value in (known or {}).items():
        value = (value or "").strip()
        if not value:
            continue
        label = "NAME" if key == "name" else key.upper()
        pairs.append((label, value))
        if key == "name":
            pairs += [("NAME", part) for part in value.split() if len(part) > 2]
    return sorted(pairs, key=lambda p: -len(p[1]))


def redact(text: str, known: dict | None = None) -> str:
    for label, value in _known_values(known):
        text = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", f"[{label}]", text, flags=re.I)
    for label, pattern in PATTERNS:
        text = pattern.sub(f"[{label}]", text)
    text = SECRET.sub(r"\1[SECRET]", text)
    return re.sub(r"\[NAME\](?:\s+\[NAME\])+", "[NAME]", text)


def find_pii(text: str, known: dict | None = None) -> list[str]:
    """Labels of any PII still present. An empty list means the text is clean."""
    found = [
        label for label, value in _known_values(known)
        if re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text, flags=re.I)
    ]
    found += [label for label, pattern in PATTERNS if pattern.search(text)]
    if SECRET.search(text):
        found.append("SECRET")
    return sorted(set(found))
