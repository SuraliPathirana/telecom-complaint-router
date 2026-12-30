"""Fail the build if a credential, AWS account ID or local config is committed."""
import re
import subprocess

from router.settings import ROOT

BAD = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|aws_secret_access_key\s*[=:]\s*\S{20,}"
                 r"|-----BEGIN [A-Z ]*PRIVATE KEY|arn:aws:iam::(?!0{12})\d{12}:|gh[pousr]_[A-Za-z0-9]{30,}"
                 r"|\bAIza[A-Za-z0-9_-]{30,}|\bAQ\.[A-Za-z0-9_-]{30,}")


def test_no_secrets_in_tracked_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    names = out.stdout.splitlines()
    assert "config.local.json" not in names
    for name in names:
        path = ROOT / name
        if path.suffix in {".md", ".py", ".yml", ".json", ".txt", ".csv", ".toml"}:
            assert not BAD.search(path.read_text(encoding="utf-8", errors="ignore")), name
