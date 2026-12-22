"""Committees of Congress, and who sits on them now, from the public
congress-legislators files. The table is replaced as a whole each time."""

import re

import psycopg
import yaml

from . import sources

ROLES = {"chairman": "Chair", "chair": "Chair", "chairwoman": "Chair", "cochairman": "Chair", "ranking member": "Ranking member",
         "vice chairman": "Vice chair", "vice chair": "Vice chair", "vice chairwoman": "Vice chair"}
FEWEST = 400          # Congress has 541 members; far fewer means a broken or half-empty file


def short(name: str) -> str:
    """'House Committee on the Judiciary' -> 'Judiciary'."""
    if name == "House Committee on House Administration":
        return "House Administration"
    return re.sub(r"^(United States )?(House|Senate) (Committee on (the )?)?", "", name)


def seats(committees: list[dict], members: dict[str, list[dict]]) -> list[dict]:
    """One entry for each person on each full committee, with the subcommittees they sit on under it."""
    found = {}
    for committee in committees:
        code = committee["thomas_id"]
        for person in members.get(code, []):
            found[(person["bioguide"], code)] = {
                "bioguide": person["bioguide"], "code": code, "name": short(committee["name"]), "url": committee.get("url"),
                "role": ROLES.get((person.get("title") or "").lower()), "subcommittees": []}
        for sub in committee.get("subcommittees") or []:
            for person in members.get(code + sub["thomas_id"], []):
                if (person["bioguide"], code) in found:
                    found[(person["bioguide"], code)]["subcommittees"].append(sub["name"])
    return list(found.values())


def run(conn: psycopg.Connection, refresh: bool = False) -> dict:
    loaded = [yaml.safe_load(sources.fetch(f"{sources.LEGISLATORS}/{name}", name, refresh).read_text())
              for name in ("committees-current.yaml", "committee-membership-current.yaml")]
    everyone = seats(*loaded)
    members = {seat["bioguide"] for seat in everyone}
    if len(members) < FEWEST:
        raise ValueError(f"only {len(members)} members of Congress have a committee in this file; keeping the last list")
    ids = dict(conn.execute("select value, person_id from person_external_id where scheme = 'bioguide'").fetchall())
    conn.execute("delete from committee_seat")
    kept = [seat for seat in everyone if seat["bioguide"] in ids]
    with conn.cursor() as cursor:
        cursor.executemany("insert into committee_seat (person_id, code, name, url, role, subcommittees) values (%s, %s, %s, %s, %s, %s)",
                           [(ids[s["bioguide"]], s["code"], s["name"], s["url"], s["role"], sorted(s["subcommittees"])) for s in kept])
    return {"members": len(members), "on_file": len({s["bioguide"] for s in kept}), "seats": len(kept)}
