"""Stages E-G for the record: labeled bills + votes and sponsorships ->
evidence -> record positions.

Rebuilds all record evidence and positions from scratch each run, which is
cheap and keeps them an exact function of the labels and votes.

Only labels both labeling runs agreed on are used, only from focused bills,
and each counts in proportion to how central its provision is to the bill.
A no vote is read as opposition at reduced weight until the stage that looks
for the person's own explanation exists.
"""

import json
from collections import defaultdict
from datetime import date

import psycopg

from engine.aggregate import Evidence, aggregate

EXTRACTOR_VERSION = "record-1"
ROLE_WEIGHT = {"main_purpose": 1.0, "major_part": 0.5, "rider": 0.1}
# A signature says less than a vote: governors sign most of what reaches them. A veto is a choice made alone.
ACTION_WEIGHT = {"sponsorship": 1.5, "cosponsorship": 1.2, "yea": 1.0, "nay": 0.6, "signed": 0.6, "vetoed": 1.0}
VOTE_TYPE_WEIGHT = {"passage": 1.0, "cloture": 0.5}
NAY_REACH = 0.5                      # how far a no vote places someone on the other side
BROKE_WITH_PARTY_BONUS = 1.5          # a vote against one's own party says more


def vote_evidence(vote: str, value: float, role: str, vote_type: str,
                  broke_with_party: bool | None, change: dict | None = None) -> tuple[float, float, str] | None:
    """(value, weight, reading) for one vote on one labeled provision, or
    None when the vote says nothing (absent, present, unscored vote type).

    `change` is set when the bill gained sections after the summary its labels
    were read from (vote_context.py). A no may then be about what was added,
    so it is not counted; a yes is, unless the whole text was replaced."""
    if vote_type == "against":                           # a vote to kill the bill: yes means no
        vote, vote_type = {"yea": "nay", "nay": "yea"}.get(vote, vote), "passage"
    if change and (vote == "nay" or change.get("replaced")):
        return None
    if vote not in ("yea", "nay") or vote_type not in VOTE_TYPE_WEIGHT:
        return None
    weight = ROLE_WEIGHT[role] * VOTE_TYPE_WEIGHT[vote_type] * ACTION_WEIGHT[vote]
    if broke_with_party:
        weight *= BROKE_WITH_PARTY_BONUS
    if vote == "yea":
        return value, weight, "supported"
    # A no vote shows the person is on the other side of this bill, not that
    # they hold the mirror image of it: voting against a sweeping bill does
    # not make someone a supporter of the opposite extreme.
    return -value * NAY_REACH, weight, "default"


def run(conn: psycopg.Connection, today: date | None = None,
        people: list[int] | None = None) -> dict:
    """`people` limits scoring to those person ids, for a pilot on one race."""
    today = today or date.today()
    axis_version = conn.execute("select max(version) from axis").fetchone()[0]
    conn.execute("delete from evidence where kind = 'record'")
    conn.execute("delete from position where kind = 'record'")

    labels = conn.execute(
        """
        select b.id, bp.role, l.axis_id, l.value, l.confidence
        from provision_axis_label l
        join bill_provision bp on bp.id = l.provision_id
        join bill b on b.id = bp.bill_id
        where l.runs_agree and b.label_kind = 'focused'
        order by b.id, bp.position, l.axis_id
        """).fetchall()
    # One label per bill and axis: when several provisions of a bill bear on
    # the same axis, the most central one speaks for the bill (the one listed
    # first when they are equally central), so a single vote is never counted
    # two or three times and the choice is the same on every run.
    strongest: dict[tuple[int, str], tuple] = {}
    for bill_id, role, axis_id, value, confidence in labels:
        current = strongest.get((bill_id, axis_id))
        if current is None or ROLE_WEIGHT[role] > ROLE_WEIGHT[current[0]]:
            strongest[(bill_id, axis_id)] = (role, axis_id, float(value), float(confidence))
    by_bill = defaultdict(list)
    for (bill_id, _), label in strongest.items():
        by_bill[bill_id].append(label)
    if not by_bill:
        conn.commit()
        return {"labelled_bills": 0, "evidence": 0, "positions": 0}
    bill_ids = list(by_bill)

    rows = []
    votes = conn.execute(
        """
        select v.person_id, rc.id, rc.bill_id, v.vote, rc.vote_type, v.broke_with_party, rc.held_on, rc.text_change
        from vote_cast v join roll_call rc on rc.id = v.roll_call_id
        where rc.bill_id = any(%s) and not rc.in_committee and (%s::bigint[] is null or v.person_id = any(%s))
          -- the labels describe what the bill became, not what it was then (reused_bills.py)
          and not coalesce((rc.as_voted->>'different')::boolean, false)
        """, (bill_ids, people, people)).fetchall()
    for person_id, roll_call_id, bill_id, vote, vote_type, broke, held_on, change in votes:
        for role, axis_id, value, confidence in by_bill[bill_id]:
            scored = vote_evidence(vote, value, role, vote_type, broke, change)
            if scored:
                rows.append((person_id, axis_id, "vote", roll_call_id, None, scored[0], scored[2],
                             confidence, scored[1], held_on))
    sponsors = conn.execute(
        "select s.person_id, s.bill_id, s.role, b.introduced_on from bill_sponsor s "
        "join bill b on b.id = s.bill_id where s.bill_id = any(%s) and b.introduced_on is not null "
        "and not coalesce((b.as_introduced->>'different')::boolean, false) "
        "and (%s::bigint[] is null or s.person_id = any(%s))",
        (bill_ids, people, people)).fetchall()
    for person_id, bill_id, sponsor_role, introduced_on in sponsors:
        source = "sponsorship" if sponsor_role == "sponsor" else "cosponsorship"
        for role, axis_id, value, confidence in by_bill[bill_id]:
            rows.append((person_id, axis_id, source, None, bill_id, value, None, confidence,
                         ROLE_WEIGHT[role] * ACTION_WEIGHT[source], introduced_on))

    # What governors did with the bills sent to them. A veto is read as a no vote
    # is: against this bill, not for its mirror image.
    for person_id, bill_id, action, acted_on in conn.execute(
            "select person_id, bill_id, action, acted_on from governor_action where bill_id = any(%s) "
            "and (%s::bigint[] is null or person_id = any(%s))", (bill_ids, people, people)).fetchall():
        for role, axis_id, value, confidence in by_bill[bill_id]:
            signed = action == "signed"
            rows.append((person_id, axis_id, "signature" if signed else "veto", None, bill_id,
                         value if signed else -value * NAY_REACH, "supported" if signed else "default", confidence,
                         ROLE_WEIGHT[role] * ACTION_WEIGHT[action], acted_on))

    with conn.cursor() as cur:
        cur.executemany(
            "insert into evidence (person_id, axis_id, axis_version, kind, source_type, roll_call_id, "
            "bill_id, value, reading, confidence, type_weight, dated, extractor_version) "
            "values (%s, %s, %s, 'record', %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [(r[0], r[1], axis_version, *r[2:], EXTRACTOR_VERSION) for r in rows])

    grouped = defaultdict(list)
    for person_id, axis_id, _, _, _, value, _, confidence, weight, dated in rows:
        grouped[(person_id, axis_id)].append(Evidence(value, confidence, dated, type_weight=weight))
    positions = 0
    for (person_id, axis_id), items in grouped.items():
        position = aggregate(items, "record", today)
        if position is None:
            continue
        positions += 1
        conn.execute(
            "insert into position (person_id, axis_id, axis_version, kind, value, confidence, spread, "
            "evidence_count, is_mixed, shifted_from) values (%s, %s, %s, 'record', %s, %s, %s, %s, %s, %s)",
            (person_id, axis_id, axis_version, position.value, position.confidence, position.spread,
             position.evidence_count, position.is_mixed, position.shifted_from))

    summary = {"labelled_bills": len(by_bill), "evidence": len(rows), "positions": positions,
               "people_with_positions": len({key[0] for key in grouped})}
    conn.execute("insert into pipeline_run (stage, finished_at, summary) values ('score-record', now(), %s)",
                 (json.dumps(summary),))
    conn.commit()
    return summary
