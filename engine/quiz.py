"""Estimating a person's position from quiz answers, and choosing what to ask
next. See docs/2-quiz-and-matching.md, sections 2.3 and 2.4.

The person's beliefs are tracked as a best guess for every axis plus how
uncertain each guess is and how the axes move together. An answer is a noisy
reading of one axis, or for a broad question of the average of several. Each
answer updates every axis it bears on, including related ones that were not
asked about directly. This is the standard method for combining uncertain
measurements (a Kalman update); it needs only additions and multiplications,
so the same code runs in a browser.
"""

from dataclasses import dataclass, field

from .bank import Bank, Question

PRIOR_VARIANCE = 2.0          # "unknown": wide compared with the -1..+1 scale
NOISE_SHARP = 0.25            # a question about one axis
NOISE_BROAD = 0.35            # a core question: a reading of several axes at once
NOISE_NARROW = 0.12           # a "how far" question between two neighboring positions

# A "how far" question is only worth asking once the person's general position
# on its axis is known and lies near the two positions it compares.
NARROW_READY = 0.45           # the axis's variance must be at or below this
TIE = 1e-9
NARROW_REACH = 0.2            # how far outside the two positions the estimate may sit

# How strongly views on two axes bundled by a topic's core question are assumed
# to go together before any data says otherwise. An assumption: to be replaced
# by the links measured between real candidates' positions.
ASSUMED_LINK = 0.3

# The five answers, as a reading on the statement-A-to-statement-B line.
ANSWERS = {"strong_a": -1.0, "a": -0.5, "between": 0.0, "b": 0.5, "strong_b": 1.0}
NOT_SURE, DONT_CARE = "not_sure", "dont_care"
# "Neither": the person turns down both statements. That places them between
# the two, but loosely: they may hold a view the pair does not offer. So it is
# read as the midpoint with extra doubt, and moves the estimate only a little.
NEITHER = "neither"
NOISE_NEITHER = 0.75

IMPORTANT = 3.0               # weight of a topic or single issue the person picked as mattering
NORMAL = 1.0


@dataclass(frozen=True)
class AxisEstimate:
    mean: float
    variance: float
    ignored: bool             # the person answered "don't care"

    @property
    def certainty(self) -> float:
        return 0.0 if self.ignored else max(0.0, 1.0 - self.variance / PRIOR_VARIANCE)


def assumed_links(bank: Bank) -> dict[tuple[str, str], float]:
    """Prior links between axes: those named together in a core question are
    assumed to lean together, in the direction that question implies."""
    links = {}
    for question in bank.questions.values():
        if not question.core:
            continue
        for axis_i, sign_i in question.loadings:
            for axis_j, sign_j in question.loadings:
                if axis_i != axis_j:
                    links[(axis_i, axis_j)] = ASSUMED_LINK * sign_i * sign_j
    return links


@dataclass
class Profile:
    """Everything known about one quiz-taker."""
    order: list[str]                                  # axis ids, fixing row/column order
    mean: list[float]
    cov: list[list[float]]
    importance: dict[str, float] = field(default_factory=dict)      # topic or axis id -> weight
    ignored: set[str] = field(default_factory=set)
    asked: list[str] = field(default_factory=list)

    @classmethod
    def start(cls, bank: Bank, importance: dict[str, float] | None = None,
              links: dict[tuple[str, str], float] | None = None) -> "Profile":
        order = list(bank.axes)
        links = assumed_links(bank) if links is None else links
        cov = [[PRIOR_VARIANCE if i == j else PRIOR_VARIANCE * links.get((a, b), 0.0)
                for j, b in enumerate(order)] for i, a in enumerate(order)]
        return cls(order=order, mean=[0.0] * len(order), cov=cov, importance=dict(importance or {}))

    def axis(self, axis_id: str) -> AxisEstimate:
        i = self.order.index(axis_id)
        return AxisEstimate(max(-1.0, min(1.0, self.mean[i])), self.cov[i][i], axis_id in self.ignored)

    def weight(self, axis_id: str, topic: str) -> float:
        """How much an issue matters to the person: picked by itself, or
        through its topic."""
        return self.importance.get(axis_id, self.importance.get(topic, NORMAL))


def _reading_weights(profile: Profile, question: Question) -> list[float]:
    """What a question measures: for one axis, that axis; for several, their
    average. Signed so that statement A reads as -1."""
    h = [0.0] * len(profile.order)
    for axis_id, loading in question.loadings:
        h[profile.order.index(axis_id)] = loading / len(question.loadings)
    return h


def _gain(profile: Profile, question: Question) -> tuple[list[float], float]:
    """(cov x h, expected variance of the reading) for a question."""
    h = _reading_weights(profile, question)
    used = [j for j in range(len(h)) if h[j]]
    cov_h = [sum(row[j] * h[j] for j in used) for row in profile.cov]
    noise = NOISE_BROAD if question.core else NOISE_NARROW if question.narrows else NOISE_SHARP
    return cov_h, sum(h[i] * cov_h[i] for i in used) + noise


def record_answer(profile: Profile, question: Question, answer: str) -> None:
    """Fold one answer into the profile."""
    profile.asked.append(question.id)
    if answer == NOT_SURE:
        return
    if answer == DONT_CARE:
        profile.ignored.update(question.axes)
        return
    h = _reading_weights(profile, question)
    cov_h, reading_variance = _gain(profile, question)
    if answer == NEITHER:
        reading_variance += NOISE_NEITHER
    low, high = question.span
    reading = (low + high) / 2 + ANSWERS.get(answer, 0.0) * (high - low) / 2
    surprise = reading - sum(h[i] * profile.mean[i] for i in range(len(h)) if h[i])
    n = len(profile.order)
    for i in range(n):
        k = cov_h[i] / reading_variance
        profile.mean[i] += k * surprise
        row = profile.cov[i]
        for j in range(n):
            row[j] -= k * cov_h[j]


def score(profile: Profile, question: Question, spread: dict[str, float] | None = None,
          bank: Bank | None = None) -> float:
    """Value of asking a question: the total uncertainty it is expected to
    remove, counting each axis by how much it matters to the person.
    For this model that does not depend on what the answer turns out to be.

    With `spread` (how much a contest's candidates differ on each axis) it
    becomes the race-quiz score: an axis the candidates agree on counts for
    nothing."""
    cov_h, reading_variance = _gain(profile, question)
    total = 0.0
    for i, axis_id in enumerate(profile.order):
        if axis_id in profile.ignored:
            continue
        weight = profile.weight(axis_id, bank.axes[axis_id].topic) if bank else 1.0
        if spread is not None:
            weight *= spread.get(axis_id, 0.0)
        total += weight * cov_h[i] ** 2 / reading_variance
    return total


def ready_to_narrow(profile: Profile, question: Question) -> bool:
    estimate = profile.axis(question.axes[0])
    low, high = question.span
    return (estimate.variance <= NARROW_READY
            and low - NARROW_REACH <= estimate.mean <= high + NARROW_REACH)


def core_questions(bank: Bank) -> list[Question]:
    return [q for q in bank.questions.values() if q.core]


def next_question(profile: Profile, bank: Bank, spread: dict[str, float] | None = None,
                  minimum_score: float = 0.02) -> Question | None:
    """The best unasked non-core question, or None when nothing is worth asking."""
    asked = set(profile.asked)
    scored = [(score(profile, q, spread, bank), q) for q in bank.questions.values()
              if not q.core and q.id not in asked and not set(q.axes) <= profile.ignored
              and (not q.narrows or ready_to_narrow(profile, q))]
    if not scored:
        return None
    # The first of any questions that tie, with a margin so that rounding in a
    # different order (the browser's copy of this code) cannot change the pick.
    best_score, best = scored[0]
    for value, question in scored[1:]:
        if value > best_score + TIE:
            best_score, best = value, question
    return best if best_score >= minimum_score else None
