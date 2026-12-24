"""Bills a governor signed or vetoed, from the state files already on disk.

Open States gives each bill's last line of history. In some states that line
says what the governor did ("Signed by Governor", "Vetoed by Governor"); in
others it only says the bill became law, which can happen with no signature,
so nothing is recorded there. The person is whoever held the office that day.
"""
from __future__ import annotations

import re

import psycopg

from . import sources, statehouse

VETOED = re.compile(r"^veto(ed)?\b|\bvetoed by|notwithstanding the objections of the governor", re.I)
OVERRIDDEN = re.compile(r"veto over(ridden|ride)|over the governor'?s veto", re.I)
NOT_WHOLE = re.compile(r"partial|line.?item", re.I)                     # some of the bill was signed
SIGNED = re.compile(r"\b(signed|approved) by (the )?gov(ernor)?\b", re.I)


def action_of(line: str | None) -> tuple[str, bool] | None:
    """('signed' | 'vetoed', overridden) from a line of a bill's history, or None when it does not say."""
    line = " ".join((line or "").split())
    if NOT_WHOLE.search(line):
        return None
    if OVERRIDDEN.search(line):
        return "vetoed", not re.search("fail", line, re.I)
    if VETOED.search(line) or re.search(r"failed to override veto", line, re.I):
        return "vetoed", False
    return ("signed", False) if SIGNED.search(line) else None


def run(conn: psycopg.Connection, commit: bool = True) -> dict:
    terms: dict[str, list[tuple]] = {}
    for state, person_id, start, end in conn.execute(
            "select state, person_id, start_date, coalesce(end_date, '9999-12-31') from office_term "
            "where office = 'governor' and start_date is not null"):
        terms.setdefault(state.lower(), []).append((person_id, start.isoformat(), end.isoformat()))
    conn.execute("delete from governor_action")
    report: dict[str, dict] = {}
    for state, session in conn.execute("select distinct jurisdiction, session from bill where jurisdiction <> 'us' order by 1, 2").fetchall():
        tally = {"signed": 0, "vetoed": 0, "governor_not_on_file": 0}
        ids = dict(conn.execute("select number, id from bill where jurisdiction = %s and session = %s", (state, session)).fetchall())
        for bill in statehouse.held_bills(state, session).values():
            found = action_of(bill.get("latest_action_description"))
            bill_id, day = ids.get(bill["identifier"]), (bill.get("latest_action_date") or "")[:10]
            if not found or not bill_id or not day:
                continue
            who = {person_id for person_id, start, end in terms.get(state, []) if start <= day < end}
            if len(who) != 1:
                tally["governor_not_on_file"] += 1
                continue
            conn.execute("insert into governor_action (bill_id, person_id, action, overridden, acted_on, said) "
                         "values (%s, %s, %s, %s, %s, %s)",
                         (bill_id, who.pop(), *found, day, " ".join(bill["latest_action_description"].split())[:300]))
            tally[found[0]] += 1
        if any(tally.values()):
            report[f"{state} {session}"] = tally
    if commit:
        conn.commit()
    return report
