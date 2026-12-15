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
    return Bank(axes, questions, topics)
