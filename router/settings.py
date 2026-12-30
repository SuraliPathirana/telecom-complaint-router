"""Shared names. Nothing in this file is secret."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGION = os.environ.get("AWS_REGION", "us-east-1")
PROJECT = "telecom-complaint-router"
PACKAGE_GROUP = f"{PROJECT}-models"
PIPELINE_NAME = f"{PROJECT}-pipeline"
ENDPOINT_NAME = f"{PROJECT}-endpoint"
SAGEMAKER_ROLE = f"{PROJECT}-sagemaker-role"
GITHUB_ROLE = f"{PROJECT}-github-deploy-role"
GUARDRAIL_NAME = f"{PROJECT}-guardrail"
MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
# AWS-owned scikit-learn image for us-east-1, used for training and serving.
SKLEARN_IMAGE = (
    "683313688378.dkr.ecr.us-east-1.amazonaws.com/sagemaker-scikit-learn:1.2-1-cpu-py3"
)
TEAMS = ["billing", "device", "fraud", "network", "sim_account"]
MIN_CONFIDENCE = 0.60  # below this a person chooses the team
LOCAL_CONFIG = ROOT / "config.local.json"


def load_local_config() -> dict:
    if not LOCAL_CONFIG.exists():
        raise SystemExit("config.local.json is missing. Run: python -m infra.setup_aws")
    return json.loads(LOCAL_CONFIG.read_text(encoding="utf-8"))
