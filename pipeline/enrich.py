"""Stage A, details: everyday names, photos and websites from Wikidata.

Wikidata records the FEC candidate id of many politicians. Looking people up
by that id gives the name they are known by, a portrait, a website and, for
anyone who has served in Congress, their Bioguide id.

That last one settles identity suggestions from the roster: when Wikidata
links a filer's FEC id to the same member of Congress the name match
suggested, two independent sources agree and the match is applied. Name
matches alone are still never applied.
"""

import json
import re
from collections import defaultdict

import psycopg
import requests

from . import roster, sources
from .names import name_tokens

SPARQL = "https://query.wikidata.org/sparql"
BATCH = 150
QUERY = """
SELECT ?item ?itemLabel ?fec ?image ?website ?bioguide ?birth ?occupationLabel WHERE {
  %s
  OPTIONAL { ?item wdt:P18 ?image }
  OPTIONAL { ?item wdt:P856 ?website }
  OPTIONAL { ?item wdt:P1157 ?bioguide }
  OPTIONAL { ?item wdt:P569 ?birth }
  OPTIONAL { ?item wdt:P106 ?occupation }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
"""


BY_FEC = 'VALUES ?fec { %s } ?item wdt:P1839 ?fec .'
BY_ITEM = 'VALUES ?item { %s }'


def lookup(keys: list[str], by: str = "fec") -> list[dict]:
    """Wikidata rows for these FEC ids (by="fec") or Wikidata ids (by="item"),
    flattened to plain dicts."""
    rows = []
    for start in range(0, len(keys), BATCH):
        batch = keys[start:start + BATCH]
        selector = BY_FEC % " ".join(f'"{k}"' for k in batch) if by == "fec" \
            else BY_ITEM % " ".join(f"wd:{k}" for k in batch)
        response = requests.post(
            SPARQL, data={"query": QUERY % selector}, timeout=120,
            headers={**sources.HEADERS, "Accept": "application/sparql-results+json"})
        response.raise_for_status()
        for binding in response.json()["results"]["bindings"]:
            rows.append({key: value["value"] for key, value in binding.items()})
    return rows


def summarize(rows: list[dict], fec_to_person: dict[str, int],
              item_to_person: dict[str, int] | None = None) -> tuple[dict[int, dict], dict[int, set]]:
    """Collapse Wikidata rows to one record per person. A row is tied to a
    person by its FEC id or, failing that, by a Wikidata id we already hold.
    Returns the records and, separately, people whose FEC ids point at more
    than one Wikidata item."""
    items = defaultdict(set)
    records: dict[int, dict] = {}
    for row in rows:
        qid = row["item"].rsplit("/", 1)[-1]
        person_id = fec_to_person.get(row.get("fec")) or (item_to_person or {}).get(qid)
        if person_id is None:
            continue
        items[person_id].add(qid)
        record = records.setdefault(person_id, {"wikidata": qid})
        label = row.get("itemLabel")
        if label and label != qid:                    # no English label comes back as the id
            record.setdefault("display_name", label)
        if row.get("image"):
            record.setdefault("photo_url", row["image"].replace("http://", "https://"))
        if row.get("website"):
            record.setdefault("website", row["website"])
        if row.get("bioguide"):
            record.setdefault("bioguide", row["bioguide"])
        if re.match(r"\d{4}-\d{2}-\d{2}T", row.get("birth", "")) and not row["birth"].endswith("-01-01T00:00:00Z"):
            record.setdefault("birth_date", row["birth"][:10])       # 1 January usually means only the year is known
        # What they do for a living. "Politician" is true of everyone here, so it says nothing.
        job = row.get("occupationLabel", "")
        if job and not re.fullmatch(r"Q\d+", job) and not NOT_A_JOB.search(job) \
                and job not in record.setdefault("occupations", []):
            record["occupations"].append(job)
    conflicts = {person_id: qids for person_id, qids in items.items() if len(qids) > 1}
    for person_id in conflicts:
        del records[person_id]
    return records, conflicts


# Wikidata's "occupation" also holds offices, stances and editors' opinions of a
# person. Only work is kept: nothing that is an elected or appointed post (those
# come from the terms on file), and nothing that labels what someone believes.
NOT_A_JOB = re.compile(
    r"^(politician|statesperson|expert|official|employee|volunteer|member|representative|legislator|advocate|"
    r"philanthropist|environmentalist|conservationist|jurisprudence|pipeline transport|pundit|political pundit|"
    r"instagrammer|trustee)$|candidate|ideolog|activist|governor|minister|mayor|member of|president|theorist", re.I)
OCCUPATIONS_KEPT = 4

ELECTION_CANDIDATES = """
SELECT ?election ?electionLabel ?cand ?candLabel WHERE {
  ?parent wdt:P31/wdt:P279* wd:Q24333627 ; wdt:P585 ?date . FILTER(YEAR(?date) = %d)
  { ?election wdt:P361 ?parent } UNION { ?parent wdt:P527 ?election }
  ?election wdt:P726 ?cand .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
"""


def same_person(wikidata_name: str, first: str, last: str) -> bool:
    """Whether a Wikidata name and a filed name can be one person: the same
    last name, and a given name in common once short forms are evened out
    ("Ken Paxton" and "Warren Kenneth Paxton")."""
    theirs = name_tokens(wikidata_name)
    family = name_tokens(last)
    if family and family <= theirs and (theirs - family) & name_tokens(first):
        return True
    # Someone who files under a married or double surname but runs under an
    # earlier one ("Arenholz, Ashley Hinson" on the ballot as "Ashley Hinson").
    words = [w for w in re.sub(r"[^\w ]", " ", wikidata_name).split() if len(w) > 1]
    surname = name_tokens(words[-1]) if words else set()
    return bool(surname) and surname <= name_tokens(first) and len(theirs & name_tokens(first, last)) >= 2


def election_matches(rows: list[dict], candidates: dict[str, list[tuple[int, str, str]]]) -> dict[int, str]:
    """person id -> Wikidata id, for people Wikidata lists as a candidate in
    the same state's election under a matching name. Two independent facts
    agreeing; anything ambiguous on either side is left alone."""
    by_state_name = {name.lower(): code for code, name in roster.STATE_NAMES.items()}
    found: dict[int, set[str]] = {}
    claimed: dict[str, set[int]] = {}
    for row in rows:
        label = row.get("electionLabel", "").lower()
        state = next((code for name, code in sorted(by_state_name.items(), key=lambda kv: -len(kv[0]))
                      if label.endswith(f" in {name}")), None)
        qid = row["cand"].rsplit("/", 1)[-1]
        for person_id, first, last in candidates.get(state, []):
            if same_person(row.get("candLabel", ""), first, last):
                found.setdefault(person_id, set()).add(qid)
                claimed.setdefault(qid, set()).add(person_id)
    return {person_id: next(iter(qids)) for person_id, qids in found.items()
            if len(qids) == 1 and len(claimed[next(iter(qids))]) == 1}


def link_by_election(conn: psycopg.Connection, cycle: int = 2026) -> int:
    """Give a Wikidata id to candidates Wikidata knows only through the
    election's own entry, not through an FEC id."""
    response = requests.post(
        SPARQL, data={"query": ELECTION_CANDIDATES % cycle}, timeout=120,
        headers={**sources.HEADERS, "Accept": "application/sparql-results+json"})
    response.raise_for_status()
    rows = [{k: v["value"] for k, v in b.items()} for b in response.json()["results"]["bindings"]]
    candidates: dict[str, list] = {}
    for state, person_id, first, last in conn.execute(
            """
            select r.state, p.id, coalesce(p.first_name, ''), p.last_name
            from race_candidate rc join race r on r.id = rc.race_id join person p on p.id = rc.person_id
            where r.cycle = %s and rc.is_active and not exists
                (select 1 from person_external_id x where x.person_id = p.id and x.scheme = 'wikidata')
            """, (cycle,)):
        candidates.setdefault(state, []).append((person_id, first, last))
    matches = election_matches(rows, candidates)
    for person_id, qid in matches.items():
        conn.execute(
            "insert into person_external_id (person_id, scheme, value) values (%s, 'wikidata', %s) "
            "on conflict (scheme, value) do nothing", (person_id, qid))
    return len(matches)


def run(conn: psycopg.Connection, refresh: bool = False) -> dict:
    linked_by_election = link_by_election(conn)
    fec_to_person = dict(conn.execute(
        "select value, person_id from person_external_id where scheme = 'fec'").fetchall())
    item_to_person = dict(conn.execute(
        "select value, person_id from person_external_id where scheme = 'wikidata'").fetchall())
    rows = lookup(sorted(fec_to_person)) + lookup(sorted(item_to_person), by="item")
    records, conflicts = summarize(rows, fec_to_person, item_to_person)

    has_bioguide = {row[0] for row in conn.execute(
        "select person_id from person_external_id where scheme = 'bioguide'")}
    by_bioguide = {p["id"]["bioguide"]: p for p in sources.legislators(refresh)}

    confirmed = 0
    for person_id, record in records.items():
        conn.execute(
            "insert into person_external_id (person_id, scheme, value) values (%s, 'wikidata', %s) "
            "on conflict (scheme, value) do nothing", (person_id, record["wikidata"]))
        conn.execute(
            "update person set display_name = coalesce(%s, display_name), "
            "photo_url = coalesce(%s, photo_url), website = coalesce(%s, website), "
            "birth_date = coalesce(birth_date, %s), occupations = %s where id = %s",
            (record.get("display_name"), record.get("photo_url"), record.get("website"), record.get("birth_date"),
             json.dumps(sorted(record["occupations"])[:OCCUPATIONS_KEPT]) if record.get("occupations") else None,
             person_id))

        bioguide = record.get("bioguide")
        if bioguide and person_id not in has_bioguide and bioguide in by_bioguide:
            roster.attach_legislator(conn, person_id, by_bioguide[bioguide])
            confirmed += 1
            conn.execute(
                "update review_item set status = case when subject->>'bioguide' = %s "
                "then 'approved' else 'rejected' end, resolved_at = now(), resolution = %s "
                "where kind = 'identity_match' and status = 'open' and (subject->>'person_id')::bigint = %s",
                (bioguide, json.dumps({"decided_by": "wikidata", "bioguide": bioguide}), person_id))

    for person_id, qids in conflicts.items():
        conn.execute(
            "insert into review_item (kind, subject, reason) values ('identity_match', %s, %s) "
            "on conflict do nothing",
            (json.dumps({"person_id": person_id, "wikidata": sorted(qids)}),
             "This person's FEC ids point at more than one Wikidata entry"))

    conn.commit()
    total = conn.execute("select count(*) from race_candidate").fetchone()[0]
    active = conn.execute("select count(*) from race_candidate where is_active").fetchone()[0]
    active_found = conn.execute(
        "select count(*) from race_candidate rc join person_external_id x on x.person_id = rc.person_id "
        "and x.scheme = 'wikidata' where rc.is_active").fetchone()[0]
    return {
        "people_found": len(records), "of_filers": total,
        "linked_through_election_entry": linked_by_election,
        "active_found": active_found, "of_active": active,
        "with_photo": sum("photo_url" in r for r in records.values()),
        "with_website": sum("website" in r for r in records.values()),
        "with_occupation": sum(bool(r.get("occupations")) for r in records.values()),
        "members_confirmed_by_wikidata": confirmed,
        "conflicts_to_review": len(conflicts),
    }
