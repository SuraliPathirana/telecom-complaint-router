"""Release criteria. Agreed before training, so results cannot influence them.

macro_f1          every team matters equally, whatever its volume
fraud_recall      a missed fraud complaint is the most costly mistake
min_class_recall  no single team may be ignored
regression        a new model may not be clearly worse than the approved one
"""
from __future__ import annotations

from typing import Callable

THRESHOLDS = {"macro_f1": 0.85, "fraud_recall": 0.90, "min_class_recall": 0.75}
MAX_REGRESSION = 0.01


def check(metrics: dict, thresholds: dict = THRESHOLDS, max_regression: float = MAX_REGRESSION) -> list[str]:
    """Return the reasons for failure. An empty list means the model passes."""
    reasons = []
    for name, minimum in thresholds.items():
        value = metrics.get(name)
        if value is None or not value >= minimum:  # also rejects NaN
            reasons.append(f"{name}={value} is below {minimum}")
    regression = metrics.get("regression", 0.0)
    if not regression <= max_regression:
        reasons.append(f"regression={regression} is above {max_regression}")
    return reasons


def register_if_passed(metrics: dict, register: Callable[[], object]) -> list[str]:
    """Local mirror of the cloud ConditionStep: register only when every check passes."""
    reasons = check(metrics)
    if not reasons:
        register()
    return reasons
