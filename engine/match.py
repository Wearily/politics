"""Comparing a person with a candidate. See docs/2-quiz-and-matching.md, 2.6.

This is the function that will also run in the browser, so it takes plain
numbers and has no database or file access.
"""

from dataclasses import dataclass
from statistics import pstdev

from .bank import Bank
from .quiz import Profile

RECORD_MIN_CONFIDENCE = 0.5   # below this the stated position is used instead
LIMITED_COVERAGE = 0.5        # below this the match is labeled "limited information"
MIN_COMPARED = 3              # with fewer issues in common than this, no percentage is shown


@dataclass(frozen=True)
class AxisPosition:
    value: float
    confidence: float
    kind: str                 # 'record' or 'stated'


# One candidate: axis id -> {"record": (value, confidence), "stated": (...)}
CandidateData = dict[str, dict[str, tuple[float, float]]]


def effective_position(axis_data: dict[str, tuple[float, float]] | None) -> AxisPosition | None:
    """Record where it exists with enough confidence, otherwise stated."""
    if not axis_data:
        return None
    record, stated = axis_data.get("record"), axis_data.get("stated")
    if record and record[1] >= RECORD_MIN_CONFIDENCE:
        return AxisPosition(record[0], record[1], "record")
    if stated:
        return AxisPosition(stated[0], stated[1], "stated")
    if record:
        return AxisPosition(record[0], record[1], "record")
    return None


@dataclass(frozen=True)
class TopicMatch:
    score: float | None       # 0..1, None when nothing could be compared
    coverage: float           # share of the topic's axes the person answered on that the candidate has a position on


@dataclass(frozen=True)
class Match:
    score: float | None       # 0..1, None when coverage is too low to show a number
    coverage: float
    limited: bool
    topics: dict[str, TopicMatch]
    used_record: int          # axes compared on the record
    used_stated: int          # axes compared on stated positions only


def match(profile: Profile, candidate: CandidateData, bank: Bank) -> Match:
    topics: dict[str, TopicMatch] = {}
    used = {"record": 0, "stated": 0}
    weighted_score = weight_total = covered = possible = 0.0

    for topic in bank.topics:
        # Only issues the person has said something about: the list is long, and
        # a candidate is not harder to compare for want of a view nobody asked for.
        axis_ids = [a for a in bank.axes_in(topic) if profile.axis(a).certainty > 0]
        agreement = weight = 0.0
        importance = 0.0            # a topic counts as much as the weightiest issue compared in it
        have = 0
        for axis_id in axis_ids:
            matters = profile.weight(axis_id, topic)
            possible += matters
            position = effective_position(candidate.get(axis_id))
            if position is None:
                continue
            have += 1
            covered += matters
            estimate = profile.axis(axis_id)
            w = matters * position.confidence * estimate.certainty
            if w > 0:
                agreement += w * (1.0 - abs(estimate.mean - position.value) / 2.0)
                weight += w
                importance = max(importance, matters)
                used[position.kind] += 1
        coverage = have / len(axis_ids) if axis_ids else 0.0
        topics[topic] = TopicMatch(agreement / weight if weight else None, coverage)

        if weight:
            weighted_score += importance * (agreement / weight)
            weight_total += importance

    coverage = covered / possible if possible else 0.0
    compared = used["record"] + used["stated"]
    score = weighted_score / weight_total if weight_total and compared >= MIN_COMPARED else None
    return Match(score, coverage, coverage < LIMITED_COVERAGE, topics, used["record"], used["stated"])


ONE_SIDED = 0.15      # race-quiz weight of an axis only one candidate has a position on


def candidate_spread(candidates: list[CandidateData], bank: Bank) -> dict[str, float]:
    """How much a contest's candidates differ on each axis (0 = they agree).
    Drives the race quiz and the order axes are shown in on a primary page."""
    spread = {}
    for axis_id in bank.axes:
        values = [p.value for p in (effective_position(c.get(axis_id)) for c in candidates) if p]
        # With one candidate on file an answer still moves that match, so the axis is worth a little.
        spread[axis_id] = pstdev(values) if len(values) > 1 else (ONE_SIDED if values else 0.0)
    return spread
