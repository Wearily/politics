"""Turning scored evidence into a position. See docs/1-candidate-positions.md,
stages F and G.
"""

import math
from dataclasses import dataclass
from datetime import date

HALF_LIFE_YEARS = {"record": 6.0, "stated": 2.0}
CONFIDENCE_SCALE = 2.0        # total weight at which confidence reaches about 0.63
MIN_TOTAL_WEIGHT = 0.5        # below this there is no position
MIXED_SPREAD = 0.6
SHIFT_WINDOW_YEARS = 2.0
SHIFT_SIZE = 0.5
GAP_SIZE = 0.5
GAP_MIN_CONFIDENCE = 0.5


@dataclass(frozen=True)
class Evidence:
    value: float              # -1..+1 on the axis
    confidence: float         # 0..1 from the scorer
    dated: date
    type_weight: float = 1.0  # sponsorship > yes vote > unexplained no vote, etc.
    specificity: float = 1.0  # concrete commitment vs. values statement


@dataclass(frozen=True)
class Position:
    value: float
    confidence: float
    spread: float
    evidence_count: int
    is_mixed: bool
    shifted_from: float | None


def _weight(item: Evidence, kind: str, today: date) -> float:
    age = max(0.0, (today - item.dated).days / 365.25)
    recency = 0.5 ** (age / HALF_LIFE_YEARS[kind])
    return item.confidence * item.type_weight * item.specificity * recency


def _mean(pairs: list[tuple[float, float]]) -> tuple[float, float]:
    total = sum(w for _, w in pairs)
    return (sum(v * w for v, w in pairs) / total if total else 0.0), total


def aggregate(evidence: list[Evidence], kind: str, today: date) -> Position | None:
    """One person, one axis, one kind. None when there is too little to say."""
    pairs = [(item.value, _weight(item, kind, today)) for item in evidence]
    value, total = _mean(pairs)
    if total < MIN_TOTAL_WEIGHT:
        return None
    # Thin evidence lowers confidence. It never pulls the value toward the
    # middle, which would make little-known candidates look moderate.
    spread = math.sqrt(sum(w * (v - value) ** 2 for v, w in pairs) / total)
    confidence = 1.0 - math.exp(-total / CONFIDENCE_SCALE)

    recent, older = [], []
    for item, (v, w) in zip(evidence, pairs):
        age = (today - item.dated).days / 365.25
        (recent if age <= SHIFT_WINDOW_YEARS else older).append((v, w))
    recent_value, recent_weight = _mean(recent)
    older_value, older_weight = _mean(older)
    shifted = (min(recent_weight, older_weight) >= MIN_TOTAL_WEIGHT
               and abs(recent_value - older_value) >= SHIFT_SIZE)

    return Position(value=value, confidence=confidence, spread=spread, evidence_count=len(evidence),
                    is_mixed=spread >= MIXED_SPREAD, shifted_from=older_value if shifted else None)


def has_gap(record: Position | None, stated: Position | None) -> bool:
    """Do what they did and what they say differ enough to flag?"""
    if record is None or stated is None:
        return False
    return (abs(record.value - stated.value) >= GAP_SIZE
            and min(record.confidence, stated.confidence) >= GAP_MIN_CONFIDENCE)
