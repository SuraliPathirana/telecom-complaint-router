"""Pipeline step 1: redact, then split by phrase group to avoid leakage."""
from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

from router.redaction import redact


def read_rows(path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path, rows) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["text", "team"])
        w.writeheader()
        w.writerows({"text": r["text"], "team": r["team"]} for r in rows)


def split(rows: list[dict], seed: int = 42) -> tuple[list[dict], list[dict]]:
    """75/25 split. Every sentence built from one phrase stays on one side."""
    groups = defaultdict(set)
    for r in rows:
        groups[r["group"].rsplit("-", 1)[0]].add(r["group"])
    rng = random.Random(seed)
    test_groups = set()
    for team in sorted(groups):
        names = sorted(groups[team])
        rng.shuffle(names)
        test_groups.update(names[: max(1, len(names) // 4)])
    train = [r for r in rows if r["group"] not in test_groups]
    test = [r for r in rows if r["group"] in test_groups]
    return train, test


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="/opt/ml/processing/input/data/complaints.csv")
    p.add_argument("--output", default="/opt/ml/processing/output")
    a = p.parse_args()
    rows = read_rows(a.input)
    for r in rows:
        r["text"] = redact(r["text"], {"name": r.get("customer_name", "")})
    train, test = split(rows)
    write_rows(f"{a.output}/train.csv", train)
    write_rows(f"{a.output}/test.csv", test)
    print(f"train={len(train)} test={len(test)}")


if __name__ == "__main__":
    main()
