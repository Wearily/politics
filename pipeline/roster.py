"""Stage A: who filed to run in each race.

Builds races and their contests from the race file, then loads every FEC
Senate filer in those states as a person attached to their race. Members and
former members of Congress are matched by FEC id to the congress-legislators
data, which supplies their other identifiers and the offices they have held.

Safe to re-run: everything is matched on outside identifiers and updated in
place.

Not done here: confirming who actually appeared on a ballot. That needs
results data and fills the candidacy table in a later step.
"""

import json
from collections import defaultdict
from dataclasses import dataclass, field

import psycopg

from . import sources
from .names import ParsedName, match_key, parse_fec_name

# The FEC's own threshold for counting as a candidate is $5,000 raised or spent.
ACTIVE_THRESHOLD = 5000

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AR": "Arkansas", "CO": "Colorado", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "ID": "Idaho", "IL": "Illinois", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MT": "Montana", "NE": "Nebraska",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NC": "North Carolina",
    "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "VA": "Virginia",
    "WV": "West Virginia", "WY": "Wyoming",
}

LEGISLATOR_ID_SCHEMES = ("bioguide", "wikidata", "govtrack", "icpsr", "lis", "votesmart", "ballotpedia")
TERM_OFFICE = {"sen": "us_senate", "rep": "us_house"}


@dataclass
class RosterEntry:
    """One person in one race, merged from one or more FEC filings."""
    state: str
    name: ParsedName
    filings: list[sources.FecCandidate]
    legislator: dict | None = None
    external_ids: dict[str, list[str]] = field(default_factory=dict)

    @property
    def lead(self) -> sources.FecCandidate:
        """The filing with the most money behind it."""
        return max(self.filings, key=lambda f: f.receipts or 0)

    @property
    def is_active(self) -> bool:
        lead = self.lead
        return max(lead.receipts or 0, lead.disbursements or 0) >= ACTIVE_THRESHOLD


def build_entries(fec: list[sources.FecCandidate], legislators: list[dict],
                  states: set[str]) -> list[RosterEntry]:
    """Group FEC filings into people. Pure function: no database."""
    by_fec = {}
    for person in legislators:
        for fec_id in person["id"].get("fec", []):
            by_fec[fec_id] = person

    groups: dict[tuple, list[sources.FecCandidate]] = defaultdict(list)
    for filing in fec:
        if filing.state not in states:
            continue
        person = by_fec.get(filing.fec_id)
        key = (filing.state, "bioguide", person["id"]["bioguide"]) if person \
            else (filing.state, "fec", filing.fec_id)
        groups[key].append(filing)

    entries = []
    for (state, _, _), filings in groups.items():
        person = by_fec.get(filings[0].fec_id)
        ids = {"fec": sorted({f.fec_id for f in filings})}
        if person:
            name = ParsedName(first=person["name"]["first"], last=person["name"]["last"],
                              suffix=person["name"].get("suffix"))
            # every FEC id the person has ever had, so later filings match too
            ids["fec"] = sorted(set(ids["fec"]) | set(person["id"].get("fec", [])))
            for scheme in LEGISLATOR_ID_SCHEMES:
                if person["id"].get(scheme):
                    ids[scheme] = [str(person["id"][scheme])]
        else:
            name = parse_fec_name(max(filings, key=lambda f: f.receipts or 0).name)
        entries.append(RosterEntry(state=state, name=name, filings=filings,
                                   legislator=person, external_ids=ids))
    return entries


def member_name_matches(entries: list[RosterEntry], legislators: list[dict]) -> list[tuple[RosterEntry, dict]]:
    """Filers not matched by FEC id whose name and state fit someone who has
    served in Congress. These are suggestions for a reviewer, never applied
    automatically: a wrong match would attach one person's votes to another."""
    by_key = defaultdict(list)
    for person in legislators:
        name = person["name"]
        firsts = {name["first"], name.get("nickname") or name["first"]}
        states = {term["state"] for term in person["terms"]}
        for first in firsts:
            for state in states:
                by_key[(state, match_key(first, name["last"]))].append(person)

    matches = []
    for entry in entries:
        if entry.legislator is not None:
            continue
        seen = set()
        for person in by_key.get((entry.state, match_key(entry.name.first, entry.name.last)), []):
            if person["id"]["bioguide"] not in seen:
                seen.add(person["id"]["bioguide"])
                matches.append((entry, person))
    return matches


def possible_duplicates(entries: list[RosterEntry]) -> list[list[RosterEntry]]:
    """Entries in the same race whose names look like the same person."""
    buckets = defaultdict(list)
    for entry in entries:
        buckets[(entry.state, match_key(entry.name.first, entry.name.last))].append(entry)
    return [group for group in buckets.values() if len(group) > 1]


# ------------------------------------------------------------------ database

def upsert_races(conn: psycopg.Connection, race_file: dict) -> dict[str, int]:
    """Create or update each race and its known contests. Returns state -> race id."""
    defaults = race_file["defaults"]
    race_ids = {}
    for spec in race_file["races"]:
        rules = {**defaults, **spec}
        state = rules["state"]
        name = f"{STATE_NAMES[state]} Senate {race_file['cycle']}" + (" (special)" if rules["special"] else "")
        race_id = conn.execute(
            """
            insert into race (cycle, office, state, seat_class, is_special, name, primary_type,
                              primary_method, primary_runoff_threshold, general_method)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (cycle, office, state, district, is_special) do update set
                seat_class = excluded.seat_class, name = excluded.name,
                primary_type = excluded.primary_type, primary_method = excluded.primary_method,
                primary_runoff_threshold = excluded.primary_runoff_threshold,
                general_method = excluded.general_method
            returning id
            """,
            (race_file["cycle"], race_file["office"], state, rules["seat_class"], rules["special"],
             name, rules["primary_type"], rules["primary_method"],
             rules.get("primary_runoff_threshold"), rules["general_method"]),
        ).fetchone()[0]
        race_ids[state] = race_id

        primary_parties = ["DEM", "REP"] if rules["primary_type"] == "partisan" else [None]
        contests = [("primary", party, rules["primary_method"], None, None) for party in primary_parties]
        contests.append(("general", None, rules["general_method"], race_file["general_date"], "race file"))
        for stage, party, method, held_on, date_source in contests:
            conn.execute(
                """
                insert into contest (race_id, stage, party, method, held_on, date_source)
                values (%s, %s, %s, %s, %s, %s)
                on conflict (race_id, stage, party) do update set
                    method = excluded.method,
                    held_on = coalesce(excluded.held_on, contest.held_on),
                    date_source = coalesce(excluded.date_source, contest.date_source)
                """,
                (race_id, stage, party, method, held_on, date_source),
            )
    return race_ids


def _find_person(conn: psycopg.Connection, external_ids: dict[str, list[str]]) -> int | None:
    for scheme, values in external_ids.items():
        row = conn.execute(
            "select person_id from person_external_id where scheme = %s and value = any(%s) limit 1",
            (scheme, values),
        ).fetchone()
        if row:
            return row[0]
    return None


def upsert_person(conn: psycopg.Connection, entry: RosterEntry) -> int:
    birth = (entry.legislator or {}).get("bio", {}).get("birthday")
    person_id = _find_person(conn, entry.external_ids)
    fields = (entry.name.full, entry.name.first, entry.name.last, entry.name.suffix, birth)
    if person_id is None:
        person_id = conn.execute(
            "insert into person (full_name, first_name, last_name, suffix, birth_date) "
            "values (%s, %s, %s, %s, %s) returning id", fields,
        ).fetchone()[0]
    else:
        conn.execute(
            "update person set full_name = %s, first_name = %s, last_name = %s, suffix = %s, "
            "birth_date = coalesce(%s, birth_date) where id = %s", (*fields, person_id),
        )
    for scheme, values in entry.external_ids.items():
        for value in values:
            conn.execute(
                "insert into person_external_id (person_id, scheme, value) values (%s, %s, %s) "
                "on conflict (scheme, value) do nothing", (person_id, scheme, value),
            )
    for term in (entry.legislator or {}).get("terms", []):
        conn.execute(
            """
            insert into office_term (person_id, office, state, district, party, start_date, end_date, source)
            values (%s, %s, %s, %s, %s, %s, %s, 'congress-legislators')
            on conflict (person_id, office, start_date) do update set
                end_date = excluded.end_date, party = excluded.party
            """,
            (person_id, TERM_OFFICE[term["type"]], term["state"],
             str(term["district"]) if term.get("district") is not None else None,
             term.get("party"), term["start"], term["end"]),
        )
    return person_id


def run(conn: psycopg.Connection, cycle: int = 2026, refresh: bool = False) -> dict:
    race_file = sources.race_file(cycle)
    states = {spec["state"] for spec in race_file["races"]}
    legislators = sources.legislators(refresh)
    entries = build_entries(sources.fec_senate_candidates(cycle, refresh), legislators, states)

    run_id = conn.execute(
        "insert into pipeline_run (stage) values ('roster') returning id").fetchone()[0]
    race_ids = upsert_races(conn, race_file)

    person_ids = {}
    for entry in entries:
        person_id = upsert_person(conn, entry)
        person_ids[id(entry)] = person_id
        lead = entry.lead
        conn.execute(
            """
            insert into race_candidate (race_id, person_id, party_code, fec_candidate_id, incumbency,
                                        receipts, disbursements, finance_as_of, is_active)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (race_id, person_id) do update set
                party_code = excluded.party_code, fec_candidate_id = excluded.fec_candidate_id,
                incumbency = excluded.incumbency, receipts = excluded.receipts,
                disbursements = excluded.disbursements, finance_as_of = excluded.finance_as_of,
                is_active = excluded.is_active
            """,
            (race_ids[entry.state], person_id, lead.party, lead.fec_id, lead.incumbency,
             lead.receipts, lead.disbursements, lead.finance_as_of, entry.is_active),
        )

    duplicates = possible_duplicates(entries)
    for group in duplicates:
        ids = sorted(person_ids[id(e)] for e in group)
        conn.execute(
            "insert into review_item (kind, subject, reason) values ('possible_duplicate', %s, %s) "
            "on conflict do nothing",
            (json.dumps({"person_ids": ids, "race_id": race_ids[group[0].state]}),
             "Same race, same last name and first name, different FEC ids"),
        )

    name_matches = member_name_matches(entries, legislators)
    for entry, person in name_matches:
        served = sorted({TERM_OFFICE[t["type"]] for t in person["terms"]})
        last_end = max(t["end"] for t in person["terms"])
        conn.execute(
            "insert into review_item (kind, subject, reason) values ('identity_match', %s, %s) "
            "on conflict do nothing",
            (json.dumps({"person_id": person_ids[id(entry)], "bioguide": person["id"]["bioguide"],
                         "race_id": race_ids[entry.state]}),
             f"Name and state match {person['name'].get('official_full') or person['name']['first'] + ' ' + person['name']['last']}, "
             f"who served in {' and '.join(served)} until {last_end}"),
        )

    summary = {
        "races": len(race_ids),
        "filers": len(entries),
        "active": sum(e.is_active for e in entries),
        "matched_to_congress": sum(e.legislator is not None for e in entries),
        "possible_duplicates": len(duplicates),
        "member_name_matches_to_review": len(name_matches),
    }
    conn.execute("update pipeline_run set finished_at = now(), summary = %s where id = %s",
                 (json.dumps(summary), run_id))
    conn.commit()
    return summary
