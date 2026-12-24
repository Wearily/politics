"""Check data/axes.yaml and data/questions.yaml, then write the readable copy.

Usage: python3 tools/check_bank.py
Exits non-zero and lists every problem if the files break a rule.
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MAX_WORDS = 20
ANCHOR_VALUES = ["-1", "-0.5", "0", "+0.5", "+1"]


def load():
    axes = yaml.safe_load((ROOT / "data/axes.yaml").read_text())
    bank = yaml.safe_load((ROOT / "data/questions.yaml").read_text())
    return axes, bank


def check(axes, bank):
    problems = []
    topic_ids, axis_topic = set(), {}

    for topic in axes["topics"]:
        if topic["id"] in topic_ids:
            problems.append(f"duplicate topic {topic['id']}")
        topic_ids.add(topic["id"])
        for axis in topic["axes"]:
            aid = axis["id"]
            if aid in axis_topic:
                problems.append(f"duplicate axis {aid}")
            axis_topic[aid] = topic["id"]
            if not set(axis.get("levels", ["federal"])) <= {"federal", "state", "local"}:
                problems.append(f"{aid}: levels are federal, state and local")
            if len(axis.get("anchors", [])) != 5:
                problems.append(f"{aid}: needs exactly 5 anchors")
            for key in ("name", "a", "b"):
                if not axis.get(key):
                    problems.append(f"{aid}: missing {key}")

    for group in axes.get("groups", []):
        for aid in group["axes"]:
            if aid not in axis_topic:
                problems.append(f"group {group['id']}: unknown axis {aid}")

    seen, core_per_topic, covered = set(), {}, set()
    for q in bank["questions"]:
        qid = q["id"]
        if qid in seen:
            problems.append(f"duplicate question {qid}")
        seen.add(qid)
        if q["topic"] not in topic_ids:
            problems.append(f"{qid}: unknown topic {q['topic']}")
        for side in ("a", "b"):
            words = len(q[side].split())
            if words > MAX_WORDS:
                problems.append(f"{qid}: statement {side} has {words} words (max {MAX_WORDS})")
        if not q.get("axes"):
            problems.append(f"{qid}: informs no axis")
        for aid, loading in q.get("axes", {}).items():
            if aid not in axis_topic:
                problems.append(f"{qid}: unknown axis {aid}")
            elif axis_topic[aid] != q["topic"] and not q.get("core"):
                problems.append(f"{qid}: axis {aid} belongs to another topic")
            if loading not in (1, -1):
                problems.append(f"{qid}: loading for {aid} must be 1 or -1")
        if q.get("core"):
            core_per_topic[q["topic"]] = core_per_topic.get(q["topic"], 0) + 1
        elif len(q.get("axes", {})) == 1:
            covered.update(q["axes"])

    for tid in sorted(topic_ids):
        if core_per_topic.get(tid, 0) > 1:          # none: only asked of people who pick it
            problems.append(f"topic {tid}: at most one core question")
    for aid in sorted(set(axis_topic) - covered):
        problems.append(f"axis {aid}: no question of its own")
    return problems


def render(axes, bank):
    by_axis, core = {}, {}
    for q in bank["questions"]:
        if q.get("core"):
            core[q["topic"]] = q
        else:
            for aid in q["axes"]:
                by_axis.setdefault(aid, []).append(q)

    n_axes = sum(len(t["axes"]) for t in axes["topics"])
    out = [
        "# 4. Axis list and question bank (draft 1)",
        "",
        "Generated from `data/axes.yaml` and `data/questions.yaml` by",
        "`tools/check_bank.py`. Edit those files, not this one.",
        "",
        f"{len(axes['topics'])} topics, {n_axes} axes, {len(bank['questions'])} questions.",
        "",
        "How to read it: each axis runs from side A (-1) to side B (+1). Which",
        "side is A is arbitrary. The five lines under an axis are what a person at",
        "each point supports; they are what the model scores against and what the",
        "site shows as a position label. Each question is a pair of statements and",
        "the person says which is closer to their view.",
        "",
    ]
    for topic in axes["topics"]:
        out += [f"## {topic['name']}", ""]
        q = core.get(topic["id"])
        if q:
            out += ["**First question, asked of everyone**", "", f"- {q['a']}", f"- {q['b']}", ""]
        for axis in topic["axes"]:
            out += [f"### {axis['name']}", "", f"A: {axis['a']}  ", f"B: {axis['b']}", ""]
            out += ["| Value | Position |", "|---|---|"]
            out += [f"| {v} | {text} |" for v, text in zip(ANCHOR_VALUES, axis["anchors"])]
            out.append("")
            for q in by_axis.get(axis["id"], []):
                first, second = (q["a"], q["b"]) if q["axes"][axis["id"]] == 1 else (q["b"], q["a"])
                out += ["Question:", "", f"- (A) {first}", f"- (B) {second}", ""]
    return "\n".join(out)


def main():
    axes, bank = load()
    problems = check(axes, bank)
    if problems:
        print("\n".join(problems))
        sys.exit(1)
    target = ROOT / "docs/4-axes-and-questions.md"
    target.write_text(render(axes, bank))
    n_axes = sum(len(t["axes"]) for t in axes["topics"])
    print(f"ok: {len(axes['topics'])} topics, {n_axes} axes, {len(bank['questions'])} questions -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
