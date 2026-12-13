"""Mastery from attempts: recency-weighted accuracy, scaled by how much evidence there is.

Only items set by the Examiner count (separation of duties): practice written by
the Author is for learning, not for measuring.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

DECAY = 0.7  # each older attempt counts 70% as much as the next newer one
FULL_EVIDENCE = 3  # attempts needed before mastery can reach 100%


def objective_mastery(
    results: Sequence[bool], *, decay: float = DECAY, full: int = FULL_EVIDENCE
) -> float:
    """`results` oldest first. Returns 0..1."""
    if not results:
        return 0.0
    n = len(results)
    weights = [decay ** (n - 1 - i) for i in range(n)]
    accuracy = sum(w for w, ok in zip(weights, results, strict=True) if ok) / sum(weights)
    return round(accuracy * min(1.0, n / full), 4)


def mean_mastery(values: Iterable[float]) -> float:
    vals = list(values)
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def gate_unlocked(milestone_mastery: float, threshold: float) -> bool:
    return milestone_mastery >= threshold - 1e-9
