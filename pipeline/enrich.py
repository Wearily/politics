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
from collections import defaultdict

import psycopg
import requests

from . import roster, sources

SPARQL = "https://query.wikidata.org/sparql"
BATCH = 150
QUERY = """
SELECT ?item ?itemLabel ?fec ?image ?website ?bioguide WHERE {
  %s
  OPTIONAL { ?item wdt:P18 ?image }
  OPTIONAL { ?item wdt:P856 ?website }
  OPTIONAL { ?item wdt:P1157 ?bioguide }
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


def summarise(rows: list[dict], fec_to_person: dict[str, int],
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
    conflicts = {person_id: qids for person_id, qids in items.items() if len(qids) > 1}
    for person_id in conflicts:
        del records[person_id]
    return records, conflicts


def run(conn: psycopg.Connection, refresh: bool = False) -> dict:
    fec_to_person = dict(conn.execute(
        "select value, person_id from person_external_id where scheme = 'fec'").fetchall())
    item_to_person = dict(conn.execute(
        "select value, person_id from person_external_id where scheme = 'wikidata'").fetchall())
    rows = lookup(sorted(fec_to_person)) + lookup(sorted(item_to_person), by="item")
    records, conflicts = summarise(rows, fec_to_person, item_to_person)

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
            "photo_url = coalesce(%s, photo_url), website = coalesce(%s, website) where id = %s",
            (record.get("display_name"), record.get("photo_url"), record.get("website"), person_id))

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
        "active_found": active_found, "of_active": active,
        "with_photo": sum("photo_url" in r for r in records.values()),
        "with_website": sum("website" in r for r in records.values()),
        "members_confirmed_by_wikidata": confirmed,
        "conflicts_to_review": len(conflicts),
    }
