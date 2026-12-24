"""Everyone sitting in Congress is on file, whether or not their seat is up.

The rosters come from races, so a senator whose seat is next up in a year the
site does not cover yet would be missing. This adds them from the
congress-legislators list, with their terms; votes, bills, committees and
speeches then load for them as for anyone else. Someone already on file under
any of their identifiers is left as they are.
"""

from datetime import date

import psycopg

from . import roster, sources


def full_name(name: dict) -> str:
    return name.get("official_full") or " ".join(filter(None, (name["first"], name["last"], name.get("suffix"))))


def run(conn: psycopg.Connection, refresh: bool = False, today: date | None = None) -> dict:
    today = (today or date.today()).isoformat()
    numbers, added = roster.load_numbers(), []
    sitting = [person for person in sources.legislators(refresh)
               if str(person["terms"][-1]["start"]) <= today < str(person["terms"][-1]["end"])]
    for person in sitting:
        ids = {scheme: [str(value) for value in (person["id"][scheme] if isinstance(person["id"][scheme], list) else [person["id"][scheme]])]
               for scheme in ("bioguide", "fec", "wikidata", "wikipedia") if person["id"].get(scheme)}
        found = roster._find_person(conn, ids)
        if found:
            if not conn.execute("select 1 from person_external_id where person_id = %s and scheme = 'bioguide'", (found,)).fetchone():
                roster.attach_legislator(conn, found, person)
            continue
        name = person["name"]
        fields = (full_name(name), name["first"], name["last"], name.get("suffix"))
        known = next((numbers[key] for key in ids.get("fec", []) if key in numbers), None)
        if known and conn.execute("select 1 from person where id = %s", (known,)).fetchone():
            known = None
        if known is None:
            known = max(roster.last_number(numbers), conn.execute("select coalesce(max(id), 0) from person").fetchone()[0]) + 1
        conn.execute("insert into person (id, full_name, first_name, last_name, suffix) overriding system value values (%s, %s, %s, %s, %s)",
                     (known, *fields))
        conn.execute("select setval(pg_get_serial_sequence('person', 'id'), (select max(id) from person))")
        roster.attach_legislator(conn, known, person)
        if ids.get("wikipedia"):
            conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, 'wikipedia', %s) on conflict do nothing",
                         (known, ids["wikipedia"][0]))
        numbers.update({key: known for key in ids.get("fec", []) if key not in numbers})
        added.append(fields[0])
    conn.commit()
    roster.save_numbers(conn, numbers)
    return {"sitting": len(sitting), "added": len(added), "names": added}
