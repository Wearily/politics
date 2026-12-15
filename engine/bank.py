"""The axis list and question bank, loaded from data/ into plain objects."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Axis:
    id: str
    topic: str
    name: str
    anchors: tuple[str, ...]


@dataclass(frozen=True)
class Question:
    id: str
    topic: str
    core: bool
    a: str
    b: str
    loadings: tuple[tuple[str, int], ...]     # (axis id, +1 or -1)
    # Where the two statements sit on the axis. Most questions set one end of
    # an axis against the other. A "how far" question sets two neighbouring
    # positions against each other, to place someone more exactly.
    span: tuple[float, float] = (-1.0, 1.0)

    @property
    def narrows(self) -> bool:
        return self.span != (-1.0, 1.0)

    @property
    def axes(self) -> tuple[str, ...]:
        return tuple(axis for axis, _ in self.loadings)


@dataclass(frozen=True)
class Bank:
    axes: dict[str, Axis]
    questions: dict[str, Question]
    topics: dict[str, str]                    # topic id -> name

    def axes_in(self, topic: str) -> list[str]:
        return [axis.id for axis in self.axes.values() if axis.topic == topic]


@cache
def load() -> Bank:
    axis_data = yaml.safe_load((DATA / "axes.yaml").read_text())
    question_data = yaml.safe_load((DATA / "questions.yaml").read_text())
    axes, topics = {}, {}
    for topic in axis_data["topics"]:
        topics[topic["id"]] = topic["name"]
        for axis in topic["axes"]:
            axes[axis["id"]] = Axis(axis["id"], topic["id"], axis["name"], tuple(axis["anchors"]))
    questions = {
        q["id"]: Question(q["id"], q["topic"], bool(q.get("core")), q["a"], q["b"],
                          tuple(q["axes"].items()))
        for q in question_data["questions"]
    }
    for axis in axes.values():
        for question in how_far_questions(axis):
            questions[question.id] = question
    return Bank(axes, questions, topics)


FIRST_PERSON = {"Supports": "I support", "Opposes": "I oppose", "Has": "I have", "Prefers": "I prefer"}


SECOND_VERBS = {"and opposes": "and oppose", "and supports": "and support", "but accepts": "but accept",
                "but is": "but am"}


def first_person(anchor: str) -> str:
    """An axis position is worded about a candidate ("Supports ..."). Asked of
    the reader it becomes "I support ...". The rest of the wording is fixed."""
    verb, _, rest = anchor.partition(" ")
    for third, first in SECOND_VERBS.items():        # "... and opposes ..." -> "... and oppose ..."
        rest = rest.replace(f" {third} ", f" {first} ")
    return f"{FIRST_PERSON.get(verb, verb)} {rest}."


def how_far_questions(axis: Axis) -> list[Question]:
    """One question for each pair of neighbouring positions on an axis, using
    the positions' own fixed wording."""
    step = 2.0 / (len(axis.anchors) - 1)
    return [Question(f"far_{axis.id}_{k}", axis.topic, False, first_person(axis.anchors[k]),
                     first_person(axis.anchors[k + 1]), ((axis.id, 1),),
                     (-1.0 + k * step, -1.0 + (k + 1) * step))
            for k in range(len(axis.anchors) - 1)]
