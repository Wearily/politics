"""Saved judgments: everything a model or a reviewer decided, kept as files.

Downloads can always be fetched again and arithmetic can always be redone,
but a reading of a bill or a page costs money or a person's time. So each one
is written under data/judgments/ the moment it is made, keyed by identifiers
that outlive any one database, and a rebuild only replays the files:

    bill_readings/<congress>.jsonl   the two readings of each bill, one line a bill
    stated/*.json                    quotes placed on scales, with the pages they are on
    pages/                           the saved pages, and index.json: url -> file
    identity.yaml                    reviewers' decisions on who is the same person

    python -m pipeline judgments apply     replay every file into the database
    python -m pipeline judgments status    what is saved, and what no longer matches

A bill's reading is tied to the exact title and summary that were read. If
Congress's summary changes, the saved reading is ignored and the bill waits to
be read again. Nothing here calls a model.
"""

import hashlib
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

import psycopg
import yaml

from engine import bank as bank_module

from . import label_bills, roster, sources, stated

ROOT = Path(__file__).resolve().parent.parent / "data" / "judgments"
TRIAL_PREFIX = "pilot "     # readings made inside a working session, to be redone by a real run


# ---- identifiers that survive a rebuild ----

def bill_key(jurisdiction: str, session: str, number: str) -> str:
    return f"{jurisdiction}/{session}/{number}"


def text_hash(title: str | None, summary: str | None) -> str:
    return hashlib.sha256(f"{title or ''}\n{summary or ''}".encode()).hexdigest()[:16]


def person_key(conn: psycopg.Connection, person_id: int) -> str | None:
    """The FEC id a person registered under for the race they are in. It has
    to be one of their own registrations: ids that arrive later, when a
    candidate is matched to a member of Congress, are not there on a rebuild
    until that match has been replayed."""
    row = conn.execute(
        "select coalesce((select min(fec_candidate_id) from race_candidate where person_id = %s), "
        "(select min(value) from person_external_id where person_id = %s and scheme = 'fec'), "
        # a governor or a mayor has never registered with the FEC
        "(select 'wikipedia:' || min(value) from person_external_id where person_id = %s and scheme = 'wikipedia'))",
        (person_id, person_id, person_id)).fetchone()
    return row[0]


def find_person(conn: psycopg.Connection, key: str) -> int | None:
    scheme, _, value = key.partition(":")
    if scheme in ("wikipedia", "bioguide"):
        row = conn.execute("select person_id from person_external_id where scheme = %s and value = %s", (scheme, value)).fetchone()
        return row[0] if row else None
    row = conn.execute(
        "select person_id from person_external_id where scheme = 'fec' and value = %s "
        "union select person_id from race_candidate where fec_candidate_id = %s limit 1", (key, key)).fetchone()
    return row[0] if row else None


# ---- bill readings ----

def _readings_file(key: str) -> Path:
    jurisdiction, session, _ = key.split("/")
    return ROOT / "bill_readings" / f"{jurisdiction}-{session}.jsonl"


def load_readings() -> dict[str, dict]:
    readings = {}
    for path in sorted((ROOT / "bill_readings").glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                readings[record["bill"]] = record
    return readings


def save_readings(records: list[dict]) -> None:
    """Add or replace readings, keeping each file sorted so changes read
    cleanly in version control."""
    by_file: dict[Path, dict[str, dict]] = defaultdict(dict)
    for record in records:
        by_file[_readings_file(record["bill"])][record["bill"]] = record
    for path, new in by_file.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = {}
        if path.exists():
            existing = {json.loads(line)["bill"]: json.loads(line)
                        for line in path.read_text().splitlines() if line.strip()}
        existing.update(new)
        path.write_text("".join(json.dumps(existing[key], sort_keys=True) + "\n" for key in sorted(existing)))


def reading(key: str, title: str | None, summary: str | None, plain: label_bills.BillLabel,
            flipped: label_bills.BillLabel, reader: str, trial: bool = False) -> dict:
    return {"bill": key, "text": text_hash(title, summary), "version": label_bills.EXTRACTOR_VERSION,
            "reader": reader, "trial": trial, "plain": plain.model_dump(), "flipped": flipped.model_dump()}


def stored_as(record: dict) -> str:
    return f"{TRIAL_PREFIX if record.get('trial') else ''}{record['version']} {record['reader']}"


def usable(record: dict | None, title: str | None, summary: str | None) -> bool:
    """A saved reading can stand in for a new model call when it is of the
    same text, by the current instructions, and was not a trial."""
    return (record is not None and not record.get("trial")
            and record["version"] == label_bills.EXTRACTOR_VERSION
            and record["text"] == text_hash(title, summary))


def apply_readings(conn: psycopg.Connection, force: bool = False) -> dict:
    bank = bank_module.load()
    readings = load_readings()
    bills = {bill_key(j, s, n): (bill_id, title, summary, labelled_with)
             for bill_id, j, s, n, title, summary, labelled_with in conn.execute(
                 "select id, jurisdiction, session, number, title, summary, labelled_with from bill")}
    counts = {"saved": len(readings), "applied": 0, "already_in_place": 0,
              "bill_not_loaded": 0, "text_changed": 0, "older_instructions": 0}
    for key, record in readings.items():
        if key not in bills:
            counts["bill_not_loaded"] += 1
            continue
        bill_id, title, summary, labelled_with = bills[key]
        if record["text"] != text_hash(title, summary):
            counts["text_changed"] += 1
            continue
        if record["version"] != label_bills.EXTRACTOR_VERSION:
            counts["older_instructions"] += 1
            continue
        if labelled_with == stored_as(record) and not force:
            counts["already_in_place"] += 1
            continue
        result = label_bills.reconcile(label_bills.BillLabel.model_validate(record["plain"]),
                                       label_bills.BillLabel.model_validate(record["flipped"]), bank)
        label_bills.store(conn, bill_id, result, stored_as(record))
        counts["applied"] += 1
    conn.commit()
    return counts


# ---- plain summaries of bills, for the votes list ----
#
# A summary says what a bill does, part by part. It is not a scoring reading:
# it names no scale and places nobody. It is shown on a vote only until the
# scoring reader has read the same bill, whose own account then takes over.

SUMMARY_ROLES = ("main_purpose", "major_part", "rider")
SUMMARY_KINDS = ("focused", "package", "not_policy")


def summary_problems(record: dict) -> list[str]:
    found = []
    if record.get("kind") not in SUMMARY_KINDS:
        found.append("kind must be focused, package or not_policy")
    parts = record.get("provisions") or []
    if not 1 <= len(parts) <= 10:
        found.append("between one and ten provisions")
    for part in parts:
        text = str(part.get("summary") or "").strip()
        if part.get("role") not in SUMMARY_ROLES or not 15 <= len(text) <= 600:
            found.append("each provision needs a role and one plain sentence")
            break
    return found


def load_summaries() -> dict[str, dict]:
    found = {}
    for path in sorted((ROOT / "bill_summaries").glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                found[record["bill"]] = record
    return found


def save_summaries(records: list[dict]) -> None:
    by_file: dict[Path, dict[str, dict]] = defaultdict(dict)
    for record in records:
        jurisdiction, session, _ = record["bill"].split("/")
        by_file[ROOT / "bill_summaries" / f"{jurisdiction}-{session}.jsonl"][record["bill"]] = record
    for path, new in by_file.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = {}
        if path.exists():
            existing = {json.loads(line)["bill"]: json.loads(line)
                        for line in path.read_text().splitlines() if line.strip()}
        existing.update(new)
        path.write_text("".join(json.dumps(existing[key], sort_keys=True) + "\n" for key in sorted(existing)))


def apply_summaries(conn: psycopg.Connection) -> dict:
    """Put each saved summary on its bill, if the bill's text is still the text that was read."""
    summaries = load_summaries()
    bills = {bill_key(j, s, n): (bill_id, text_hash(title, summary)) for bill_id, j, s, n, title, summary in
             conn.execute("select id, jurisdiction, session, number, title, summary from bill")}
    counts = {"saved": len(summaries), "applied": 0, "bill_not_loaded": 0, "text_changed": 0}
    conn.execute("update bill set plain_reading = null where plain_reading is not null")
    for key, record in summaries.items():
        if key not in bills:
            counts["bill_not_loaded"] += 1
        elif bills[key][1] != record["text"]:
            counts["text_changed"] += 1
        else:
            conn.execute("update bill set plain_reading = %s where id = %s",
                         (json.dumps({"kind": record["kind"], "provisions": record["provisions"],
                                      "cut_short": bool(record.get("cut_short"))}), bills[key][0]))
            counts["applied"] += 1
    conn.commit()
    return counts


# ---- stated positions ----

def load_pages() -> dict[str, str]:
    index = json.loads((ROOT / "pages" / "index.json").read_text())
    return {url: (ROOT / "pages" / name).read_text() for url, name in index.items()}


def save_page(url: str, name: str, body: str) -> None:
    folder = ROOT / "pages"
    folder.mkdir(parents=True, exist_ok=True)
    index_path = folder / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    index[url] = name
    (folder / name).write_text(body)
    index_path.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n")


def apply_stated(conn: psycopg.Connection, today: date | None = None) -> dict:
    """Every file of quotes, as one load. Items name people by FEC id; anyone
    not on the roster is counted and skipped."""
    pages = load_pages()
    items, unknown = [], set()
    files = sorted((ROOT / "stated").glob("*.json"))
    for path in files:
        data = json.loads(path.read_text())
        pages |= data.get("pages", {})            # the Record is kept as the passages read, not whole pages
        for item in data["items"]:
            person_id = find_person(conn, item["person"])
            if person_id is None:
                unknown.add(item["person"])
                continue
            items.append({**item, "person_id": person_id, "fetched_on": item.get("fetched_on", data["fetched_on"])})
    result = stated.load(conn, items, pages, today)
    return {"files": len(files), **result, "people_not_on_roster": sorted(unknown)}


# ---- reviewers' identity decisions ----

def load_identity() -> list[dict]:
    path = ROOT / "identity.yaml"
    return yaml.safe_load(path.read_text()) or [] if path.exists() else []


def record_identity(fec: str, bioguide: str, approved: bool, note: str | None) -> None:
    decisions = [d for d in load_identity() if not (d["fec"] == fec and d["bioguide"] == bioguide)]
    decisions.append({"fec": fec, "bioguide": bioguide,
                      "decision": "approved" if approved else "rejected", "note": note})
    decisions.sort(key=lambda d: (d["fec"], d["bioguide"]))
    path = ROOT / "identity.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    header = ("# Reviewers' answers to: is this candidate the member of Congress with this id?\n"
              "# Written by `python -m pipeline review approve|reject`; replayed on a rebuild.\n")
    path.write_text(header + yaml.safe_dump(decisions, sort_keys=False, allow_unicode=True))


def apply_identity(conn: psycopg.Connection) -> dict:
    members = None
    counts = {"saved": 0, "attached": 0, "already_in_place": 0, "person_not_on_roster": 0}
    for decision in load_identity():
        counts["saved"] += 1
        person_id = find_person(conn, decision["fec"])
        if person_id is None:
            counts["person_not_on_roster"] += 1
            continue
        approved = decision["decision"] == "approved"
        has_id = conn.execute(
            "select 1 from person_external_id where person_id = %s and scheme = 'bioguide' and value = %s",
            (person_id, decision["bioguide"])).fetchone()
        if approved and not has_id:
            members = members or {m["id"]["bioguide"]: m for m in sources.legislators()}
            roster.attach_legislator(conn, person_id, members[decision["bioguide"]])
            counts["attached"] += 1
        else:
            counts["already_in_place"] += 1
        conn.execute(
            "update review_item set status = %s, resolved_at = now(), resolution = %s "
            "where kind = 'identity_match' and status = 'open' "
            "and (subject->>'person_id')::bigint = %s and subject->>'bioguide' = %s",
            ("approved" if approved else "rejected",
             json.dumps({"decided_by": "reviewer", "note": decision.get("note"), "replayed": True}),
             person_id, decision["bioguide"]))
    conn.commit()
    return counts


def status(conn: psycopg.Connection) -> dict:
    readings = load_readings()
    bills = {bill_key(j, s, n): text_hash(title, summary) for j, s, n, title, summary in conn.execute(
        "select jurisdiction, session, number, title, summary from bill")}
    stated_items = sum(len(json.loads(path.read_text())["items"]) for path in (ROOT / "stated").glob("*.json"))
    return {
        "bill_readings": len(readings),
        "of_which_trial": sum(bool(r.get("trial")) for r in readings.values()),
        "bill_not_loaded": sum(key not in bills for key in readings),
        "text_changed_since_read": sum(key in bills and bills[key] != r["text"] for key, r in readings.items()),
        "older_instructions": sum(r["version"] != label_bills.EXTRACTOR_VERSION for r in readings.values()),
        "stated_quotes": stated_items,
        "identity_decisions": len(load_identity()),
    }


def apply(conn: psycopg.Connection, force: bool = False) -> dict:
    from . import issue_readings            # which itself reads this module's files
    return {"identity": apply_identity(conn), "bill_readings": apply_readings(conn, force),
            "later_issues": issue_readings.apply(conn),
            "bill_summaries": apply_summaries(conn),
            "stated": apply_stated(conn)}
