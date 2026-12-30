"""Pipeline step 2: train TF-IDF + logistic regression and package it for SageMaker."""
from __future__ import annotations

import argparse
import random
import shutil
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from router.preprocess import read_rows


def corrupt(labels: list[str], fraction: float, seed: int = 7) -> list[str]:
    """Shuffle a share of the labels. Only used to prove that the gate works."""
    rng = random.Random(seed)
    idx = [i for i in range(len(labels)) if rng.random() < fraction]
    values = [labels[i] for i in idx]
    rng.shuffle(values)
    out = list(labels)
    for i, v in zip(idx, values):
        out[i] = v
    return out


def train(rows: list[dict], ngram_max: int = 1, c: float = 2.0, label_noise: float = 0.0, fraud_weight: float = 2.0):
    """fraud_weight > 1 makes a missed fraud complaint cost more than other mistakes."""
    labels = [r["team"] for r in rows]
    if label_noise > 0:
        labels = corrupt(labels, label_noise)
    counts = Counter(labels)
    weights = {t: len(labels) / (len(counts) * n) for t, n in counts.items()}
    weights["fraud"] *= fraud_weight
    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, ngram_max), sublinear_tf=True, strip_accents="unicode"),
        LogisticRegression(C=c, max_iter=2000, class_weight=weights),
    )
    return model.fit([r["text"] for r in rows], labels)


def package(model, output_dir) -> Path:
    """model.tar.gz layout expected by the SageMaker scikit-learn container."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        joblib.dump(model, f"{tmp}/model.joblib")
        shutil.copy(Path(__file__).with_name("inference.py"), f"{tmp}/inference.py")
        target = out / "model.tar.gz"
        with tarfile.open(target, "w:gz") as tar:
            tar.add(f"{tmp}/model.joblib", "model.joblib")
            tar.add(f"{tmp}/inference.py", "code/inference.py")
    return target


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="/opt/ml/processing/input/data")
    p.add_argument("--output", default="/opt/ml/processing/model")
    p.add_argument("--ngram-max", type=int, default=1)
    p.add_argument("--c", type=float, default=2.0)
    p.add_argument("--label-noise", type=float, default=0.0)
    p.add_argument("--fraud-weight", type=float, default=2.0)
    a = p.parse_args()
    model = train(read_rows(f"{a.data}/train.csv"), a.ngram_max, a.c, a.label_noise, a.fraud_weight)
    print("saved", package(model, a.output))


if __name__ == "__main__":
    main()
