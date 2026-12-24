"""Issues that matter in one race only. See data/race_issues/README.md.

Each is a scale like the national ones, tied to its race. The files are
checked hard, because this is the one place a reader (a person or the AI)
adds a new question to the site rather than placing someone on an old one.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import psycopg
import yaml

from . import publish

FOLDER = Path(__file__).resolve().parent.parent / "data" / "race_issues"
TOPIC = "race"
TOPIC_NAME = "In this race"
MOST_PER_RACE = 3
SHOWN_FROM = 2            # candidates placed on it before the site shows it
_LOADED = re.compile(r"\b(liberals?|conservatives?|democrats?|republicans?|left-wing|right-wing|leftists?|radicals?|extremists?)\b", re.I)


class Invalid(ValueError):
    pass


def axis_id(cycle: int, address: str, issue_id: str) -> str:
    return f"race_{cycle}_{address.replace('-', '_')}_{issue_id}"


def problems(issue: dict) -> list[str]:
    """Everything wrong with one issue as written; empty when it may be loaded."""
    found = []
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", str(issue.get("id", ""))):
        found.append("id must be short, lower case letters, digits and _")
    for key in ("name", "a", "b", "why"):
        if not str(issue.get(key) or "").strip():
            found.append(f"{key} is missing")
    anchors = issue.get("anchors") or []
    if len(anchors) != 5 or not all(str(a).strip() for a in anchors):
        found.append("anchors must be five steps from a to b")
    question = issue.get("question") or {}
    if not (str(question.get("a") or "").strip() and str(question.get("b") or "").strip()):
        found.append("question needs both statements, a and b")
    sources = issue.get("sources") or []
    if len({s for s in sources if str(s).startswith("https://")}) < 2:
        found.append("two https sources are needed, showing it is contested in this race")
    if issue.get("added_by") not in ("ai", "reviewer"):
        found.append("added_by must be ai or reviewer")
    words = " ".join(str(v) for v in [issue.get("name"), issue.get("a"), issue.get("b"), *anchors,
                                      question.get("a"), question.get("b")])
    loaded = sorted({w.lower() for w in _LOADED.findall(words)})
    if loaded:
        found.append(f"wording names a side or labels one: {', '.join(loaded)}")
    return found


def read_files(folder: Path = FOLDER) -> dict[tuple[int, str], list[dict]]:
    """(cycle, race address) -> its issues. Raises Invalid with every problem found."""
    races, wrong = {}, []
    for path in sorted(folder.glob("*.yaml")):
        named = re.fullmatch(r"(\d{4})-([a-z0-9-]+)", path.stem)
        if not named:
            wrong.append(f"{path.name}: name it <cycle>-<race address>.yaml")
            continue
        issues = (yaml.safe_load(path.read_text()) or {}).get("issues") or []
        if len(issues) > MOST_PER_RACE:
            wrong.append(f"{path.name}: {len(issues)} issues; at most {MOST_PER_RACE} per race")
        if len({issue.get("id") for issue in issues}) != len(issues):
            wrong.append(f"{path.name}: two issues share an id")
        for issue in issues:
            wrong += [f"{path.name}, {issue.get('id', '?')}: {problem}" for problem in problems(issue)]
        races[(int(named.group(1)), named.group(2))] = issues
    if wrong:
        raise Invalid("; ".join(wrong))
    return races


def run(conn: psycopg.Connection, folder: Path = FOLDER, commit: bool = True) -> dict:
    files = read_files(folder)
    addresses = {(cycle, publish.slug(state, special, district, office, cycle if office == "us_president" else None)): race_id
                 for race_id, state, special, district, office, cycle in conn.execute(
                     "select id, state, is_special, district, office, cycle from race")}
    version = conn.execute("select coalesce(max(version), 1) from axis where race_id is null").fetchone()[0]
    conn.execute("insert into topic (id, name, position) values (%s, %s, 999) "
                 "on conflict (id) do update set name = excluded.name", (TOPIC, TOPIC_NAME))
    kept, no_race = [], []
    for (cycle, address), issues in files.items():
        race_id = addresses.get((cycle, address))
        if race_id is None:
            no_race.append(f"{cycle}-{address}")
            continue
        for place, issue in enumerate(issues):
            key = axis_id(cycle, address, issue["id"])
            detail = {"question": issue["question"], "why": issue["why"], "sources": issue["sources"],
                      "added_by": issue["added_by"], "added_on": str(issue.get("added_on") or "")}
            conn.execute(
                "insert into axis (id, topic_id, name, pole_a, pole_b, anchors, version, position, race_id, detail) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict (id) do update set "
                "name = excluded.name, pole_a = excluded.pole_a, pole_b = excluded.pole_b, anchors = excluded.anchors, "
                "version = excluded.version, position = excluded.position, race_id = excluded.race_id, detail = excluded.detail",
                (key, TOPIC, issue["name"], issue["a"], issue["b"], json.dumps(issue["anchors"]), version, place,
                 race_id, json.dumps(detail)))
            kept.append(key)
    # An issue taken out of its file goes, with whatever was placed on it.
    gone = [row[0] for row in conn.execute("select id from axis where race_id is not null and not id = any(%s)", (kept,))]
    for table in ("evidence", "position", "provision_axis_label"):
        conn.execute(f"delete from {table} where axis_id = any(%s)", (gone,))
    conn.execute("delete from axis where id = any(%s)", (gone,))
    if commit:
        conn.commit()
    return {"issues": len(kept), "removed": gone, "files_for_races_not_loaded": no_race, "waiting": waiting(conn)}


def placed(conn: psycopg.Connection) -> dict[str, int]:
    """axis id -> how many of its race's candidates have a position on it."""
    return dict(conn.execute(
        "select a.id, count(distinct p.person_id) from axis a "
        "left join race_candidate rc on rc.race_id = a.race_id "
        "left join position p on p.axis_id = a.id and p.person_id = rc.person_id "
        "where a.race_id is not null group by a.id"))


def waiting(conn: psycopg.Connection) -> list[str]:
    """Issues not shown yet because fewer than two candidates are placed on them."""
    return sorted(key for key, count in placed(conn).items() if count < SHOWN_FROM)


def for_race(conn: psycopg.Connection, race_id: int) -> list[dict]:
    """The race's issues that are ready to show, in the shape the site reads."""
    counts = placed(conn)
    return [{"axis": {"id": key, "topic": TOPIC, "name": name, "a": a, "b": b, "anchors": anchors},
             "question": {"id": "q_" + key, "topic": TOPIC, "core": False, "a": detail["question"]["a"],
                          "b": detail["question"]["b"], "axes": {key: 1}},
             "why": detail["why"], "sources": detail["sources"]}
            for key, name, a, b, anchors, detail in conn.execute(
                "select id, name, pole_a, pole_b, anchors, detail from axis where race_id = %s order by position",
                (race_id,))
            if counts.get(key, 0) >= SHOWN_FROM]
