"""Find a Bedrock model this account can use now, and save it in config.local.json.

New accounts can have very low daily token limits, which differ by model and region.
Each candidate gets the real prompt with redacted sample text, and its answer must
pass the same checks as in the application. Stops at the first success.

python -m scripts.find_bedrock_model
"""
from __future__ import annotations

import json

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from router import settings as s
from router.clients import FoundationModel
from router.redaction import redact
from router.safety import OutputRejected, parse, policy_check

REGIONS = ["us-east-1", "us-west-2", "us-east-2", "eu-west-1", "ap-south-1", "ap-southeast-2"]
PROVIDERS = ["amazon", "openai", "qwen", "mistral", "meta"]
SKIP = ("embed", "rerank", "sonic", "canvas", "reel", "premier", "guard", "titan", "image", "voxtral")


def provider_of(model_id: str) -> str:
    return next((p for p in PROVIDERS if p in model_id.split(".")[:2]), "")


def candidates(region: str) -> list[str]:
    bedrock = boto3.client("bedrock", region_name=region)
    ids = [m["modelId"] for m in bedrock.list_foundation_models(
        byOutputModality="TEXT", byInferenceType="ON_DEMAND")["modelSummaries"]
        if m.get("modelLifecycle", {}).get("status") == "ACTIVE"]
    ids += [p["inferenceProfileId"] for page in bedrock.get_paginator("list_inference_profiles").paginate(
        typeEquals="SYSTEM_DEFINED") for p in page["inferenceProfileSummaries"] if p["status"] == "ACTIVE"]
    return [i for i in dict.fromkeys(ids) if provider_of(i) and not any(w in i for w in SKIP)]


def main() -> None:
    cfg = s.load_local_config()
    sample = json.loads((s.ROOT / "samples" / "billing.json").read_text(encoding="utf-8"))
    text = redact(sample["text"], {k: sample[k] for k in ("name", "nic", "phone", "email")})
    pairs = []
    for region in REGIONS:
        try:
            pairs += [(region, m) for m in candidates(region)]
        except (ClientError, BotoCoreError) as e:
            print(f"{region}: cannot list models ({type(e).__name__})")
    pairs.sort(key=lambda x: PROVIDERS.index(provider_of(x[1])))  # Amazon models first, in every region
    print(f"Testing up to {len(pairs)} options\n")
    for region, model in pairs:
        try:
            note = parse(FoundationModel(model, region=region).generate(text, "billing"))
            policy_check(note)
        except ClientError as e:
            print(f"{region:<15}{model:<50}{e.response['Error']['Code']}: {e.response['Error']['Message'][:70]}")
            continue
        except (OutputRejected, BotoCoreError, KeyError) as e:
            print(f"{region:<15}{model:<50}{type(e).__name__}: {e}")
            continue
        cfg.update(bedrock_model_id=model, bedrock_region=region)
        s.LOCAL_CONFIG.write_text(json.dumps(cfg, indent=2))
        print(f"{region:<15}{model:<50}WORKS\n\nSaved. The application will now use {model} in {region}.")
        return
    raise SystemExit("\nNo model is available to this account right now.")


if __name__ == "__main__":
    main()
