"""Publishes the axis list and question bank as the one static file the site
reads, and writes a worked example the browser scoring code is tested against.

    python tools/export_bank.py
"""

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import bank as bank_module, match as match_module, quiz  # noqa: E402

BANK_FILE = ROOT / "web" / "public" / "data" / "bank.json"
EXAMPLE_FILE = ROOT / "web" / "lib" / "quiz.example.json"


def bank_json() -> dict:
    axis_data = yaml.safe_load((ROOT / "data" / "axes.yaml").read_text())
    question_data = yaml.safe_load((ROOT / "data" / "questions.yaml").read_text())
    return {
        "version": axis_data["version"],
        "topics": [{"id": t["id"], "name": t["name"]} for t in axis_data["topics"]],
        "groups": axis_data.get("groups", []),
        "axes": [{"id": a["id"], "topic": t["id"], "name": a["name"], "a": a["a"], "b": a["b"],
                  "anchors": a["anchors"], "levels": a.get("levels", ["federal", "state"]), "tags": a.get("tags", [])}
                 for t in axis_data["topics"] for a in t["axes"]],
        "questions": [{"id": q["id"], "topic": q["topic"], "core": bool(q.get("core")),
                       "a": q["a"], "b": q["b"], "axes": q["axes"]}
                      for q in question_data["questions"]]
                     + [{"id": q.id, "topic": q.topic, "core": False, "a": q.a, "b": q.b,
                         "axes": dict(q.loadings), "span": list(q.span)}
                        for q in bank_module.load().questions.values() if q.narrows],
    }


def example() -> dict:
    """A fixed run through the quiz: every core question, then up to seventy chosen
    by the engine. The browser code must pick the same questions and reach the
    same numbers."""
    bank = bank_module.load()
    cycle = ["strong_a", "b", "between", "a", "strong_b", "not_sure", "b", "a", "dont_care", "neither"]
    importance = {"econ": quiz.IMPORTANT, "health": quiz.IMPORTANT, "guns_weapons": quiz.IMPORTANT, "land_water": quiz.IMPORTANT}
    profile = quiz.Profile.start(bank)
    answers = []
    for i, question in enumerate(quiz.core_questions(bank)):
        answer = cycle[i % len(cycle)]
        quiz.record_answer(profile, question, answer)
        answers.append([question.id, answer])
    profile.importance = importance
    for i in range(70):                 # far enough to reach the "how far" questions
        question = quiz.next_question(profile, bank)
        if question is None:
            break
        answer = cycle[(i * 2 + 1) % len(cycle)]
        quiz.record_answer(profile, question, answer)
        answers.append([question.id, answer])
    # Three made-up candidates with patchy data, to check matching and the race quiz.
    candidates = []
    for c in range(3):
        data = {}
        for i, axis in enumerate(profile.order):
            entry = {}
            if (i + c) % 3 != 0:
                entry["record"] = [round(((i * 7 + c * 5) % 9 - 4) / 4, 2), round(0.3 + ((i + c) % 5) * 0.15, 2)]
            if (i + 2 * c) % 4 == 0:
                entry["stated"] = [round(((i * 3 + c * 11) % 9 - 4) / 4, 2), 0.6]
            if c == 2 and i > 8:
                entry = {}                      # a candidate with very little known
            if entry:
                data[axis] = entry
        candidates.append(data)
    as_engine = [{axis: {kind: tuple(pair) for kind, pair in entry.items()} for axis, entry in c.items()}
                 for c in candidates]
    matches = []
    for data in as_engine:
        m = match_module.match(profile, data, bank)
        matches.append({"score": m.score, "coverage": m.coverage, "limited": m.limited,
                        "used_record": m.used_record, "used_stated": m.used_stated,
                        "topics": {t: {"score": tm.score, "coverage": tm.coverage} for t, tm in m.topics.items()}})
    spread = match_module.candidate_spread(as_engine, bank)
    race_question = quiz.next_question(profile, bank, spread)
    return {
        "candidates": candidates, "matches": matches, "spread": spread,
        "race_question": race_question.id if race_question else None,
        "core_count": len(quiz.core_questions(bank)),
        "importance": importance,
        "answers": answers,
        "axes": {axis: {"mean": profile.axis(axis).mean, "variance": profile.axis(axis).variance,
                        "ignored": profile.axis(axis).ignored} for axis in profile.order},
    }


def main() -> None:
    BANK_FILE.parent.mkdir(parents=True, exist_ok=True)
    BANK_FILE.write_text(json.dumps(bank_json(), separators=(",", ":"), ensure_ascii=False) + "\n")
    EXAMPLE_FILE.write_text(json.dumps(example(), indent=1) + "\n")
    print(f"wrote {BANK_FILE.relative_to(ROOT)} and {EXAMPLE_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
