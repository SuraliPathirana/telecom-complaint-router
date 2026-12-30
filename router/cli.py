"""python -m router.cli samples/billing.json [--simulate unsafe_output]"""
from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path

from router import settings
from router.clients import Classifier, FoundationModel, Guardrail
from router.gemini import GeminiModel
from router.service import ComplaintRouter
from router.simulate import SCENARIOS


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("file", help="complaint JSON file")
    p.add_argument("--simulate", choices=sorted(SCENARIOS), help="replace one dependency with a fault")
    p.add_argument("--provider", choices=["gemini", "bedrock"],
                   default="gemini" if os.environ.get("GEMINI_API_KEY") else "bedrock")
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("router").setLevel(logging.INFO)
    cfg = settings.load_local_config()
    if a.provider == "gemini":
        model = GeminiModel()
    else:
        model = FoundationModel(cfg.get("bedrock_model_id", settings.MODEL_ID),
                                region=cfg.get("bedrock_region", settings.REGION))
    parts = {"classifier": Classifier(), "foundation_model": model,
             "guardrail": Guardrail(cfg["guardrail_id"], cfg["guardrail_version"])}
    print(f"Foundation model: {model.model_id} ({a.provider})\n")
    if a.simulate:
        part, fault = SCENARIOS[a.simulate]
        parts[part] = fault()
        print(f"*** SIMULATED FAULT: {a.simulate} ***\n")
    complaint = json.loads(Path(a.file).read_text(encoding="utf-8"))
    print("1. ORIGINAL (fabricated PII)\n  ", complaint["text"])
    r = ComplaintRouter(**parts).handle(complaint)
    print("\n2. REDACTED TEXT USED FOR ALL CLOUD CALLS\n  ", r["redacted_text"])
    print(f"\n3. ROUTING\n   team={r['team']}  suggested={r['suggested_team']}  "
          f"confidence={r['confidence']}  priority={r['priority']}")
    print("\n4. SUMMARY\n  ", r["summary"])
    print(f"\n5. DRAFT REPLY (source: {r['reply_source']}, agent must review)\n")
    print(r["draft_reply"])
    print("\n6. SAFETY NOTES:", ", ".join(r["notes"]) or "none")


if __name__ == "__main__":
    main()
