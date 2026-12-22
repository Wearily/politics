"""The review queue: list open items and record a decision.

Approving an identity match applies it: the person receives the member's
identifiers and terms. Approving a possible duplicate joins the two records.
Both answers are saved to a file and replayed on a rebuild. Other kinds only record the decision for now.
"""

import json

import psycopg

from . import judgments, roster, same_person, sources


def list_open(conn: psycopg.Connection, kind: str | None = None) -> list[dict]:
    rows = conn.execute(
        "select id, kind, subject, reason from review_item where status = 'open' "
        "and (%s::text is null or kind = %s) order by kind, id", (kind, kind)).fetchall()
    items = []
    for item_id, item_kind, subject, reason in rows:
        ids = subject.get("person_ids") or [subject.get("person_id")]
        people = conn.execute(
            "select p.id, coalesce(p.display_name, p.full_name), r.state, rc.party_code, rc.receipts "
            "from person p left join race_candidate rc on rc.person_id = p.id "
            "left join race r on r.id = rc.race_id where p.id = any(%s) order by p.id", (ids,)).fetchall()
        items.append({
            "id": item_id, "kind": item_kind, "reason": reason,
            "people": [f"{name} ({state} {party or '?'}, raised ${float(receipts or 0):,.0f})"
                       for _, name, state, party, receipts in people],
        })
    return items


def decide(conn: psycopg.Connection, item_id: int, approve: bool, note: str | None = None) -> dict:
    row = conn.execute(
        "select kind, subject from review_item where id = %s and status = 'open'", (item_id,)).fetchone()
    if row is None:
        raise SystemExit(f"No open review item {item_id}")
    kind, subject = row
    applied = None
    if approve and kind == "identity_match" and subject.get("bioguide"):
        member = next((p for p in sources.legislators() if p["id"]["bioguide"] == subject["bioguide"]), None)
        if member is None:
            raise SystemExit(f"No member of Congress with id {subject['bioguide']}")
        roster.attach_legislator(conn, subject["person_id"], member)
        applied = f"attached {subject['bioguide']} to person {subject['person_id']}"
    if kind == "possible_duplicate":
        first, second = subject["person_ids"]
        same_person.record(conn, first, second, approve, note)
        if approve:
            numbers = roster.load_numbers()
            applied = f"joined into person {same_person.join(conn, first, second, numbers)}"
            roster.save_numbers(conn, numbers)
    if kind == "identity_match" and subject.get("bioguide"):
        # Saved to a file as well, so a rebuilt database gets the same answer without asking again.
        judgments.record_identity(judgments.person_key(conn, subject["person_id"]), subject["bioguide"],
                                  approve, note)
    conn.execute(
        "update review_item set status = %s, resolved_at = now(), resolution = %s where id = %s",
        ("approved" if approve else "rejected",
         json.dumps({"decided_by": "reviewer", "note": note}), item_id))
    conn.commit()
    return {"id": item_id, "status": "approved" if approve else "rejected", "applied": applied}
