"""Facts entered by hand (data/corrections.yaml).

Two kinds: a corrected fact about someone on file, and a candidate no source
lists yet. Both name the page they came from, both are applied after the
downloads on every run, and a mistake in the file stops the run rather than
being skipped.

    python -m pipeline correct 5722 birth_date=1963-05-14 --source https://...
    python -m pipeline add-candidate --race mi-07 --name "Pat Doe" --party DEM --source https://...
"""

import json
import re
from datetime import date

import psycopg
import yaml

from . import field, roster, sources
from .names import name_tokens

FILE = sources.ROOT / "data" / "corrections.yaml"
PERSON = {"display_name", "photo_url", "website", "campaign_website", "birth_date", "role_note"}
LINKS = {"photo_url", "website", "campaign_website"}
RACE = {"withdrew", "party_code"}                 # true of someone in one race only


def load() -> dict:
    found = yaml.safe_load(FILE.read_text()) or {}
    return {"corrections": found.get("corrections") or [], "candidates": found.get("candidates") or []}


def _is_link(value) -> bool:
    return isinstance(value, str) and bool(re.match(r"https://[^/\s]+\.[^/\s]+", value))


def problems(entry: dict, kind: str = "corrections") -> list[str]:
    """What is wrong with one entry as written, before looking anyone up."""
    found = []
    needed = ("person", "name", "set", "source") if kind == "corrections" else ("race", "name", "source")
    found += [f"missing {key}" for key in needed if not entry.get(key)]
    if entry.get("source") and not _is_link(entry["source"]):
        found.append("source must be an https address")
    if kind == "candidates":
        if entry.get("name") and len(entry["name"].split()) < 2:
            found.append("give a first and last name")
        return found
    for key, value in (entry.get("set") or {}).items():
        if key not in PERSON | RACE:
            found.append(f"{key} cannot be set here (known: {', '.join(sorted(PERSON | RACE))})")
        elif key in RACE and not entry.get("race"):
            found.append(f"{key} needs a race")
        elif key == "withdrew" and not isinstance(value, bool):
            found.append("withdrew must be true or false")
        elif key in LINKS and value is not None and not _is_link(value):
            found.append(f"{key} must be an https address, or null to clear it")
        elif key == "birth_date":
            try:
                born = date.fromisoformat(str(value))
                if not 18 <= date.today().year - born.year <= 110:
                    found.append(f"birth_date {value} is not an adult's")
            except ValueError:
                found.append("birth_date must be written YYYY-MM-DD")
    return found


def race_ids(conn: psycopg.Connection) -> dict[str, int]:
    from .publish import slug
    return {slug(state, special, district, office, cycle): race_id
            for race_id, state, special, district, office, cycle in conn.execute(
                "select id, state, is_special, district, office, cycle from race order by cycle")}


def current_number(numbers: dict[str, int], person_id: int) -> int:
    """Follow joins: an entry written for a page that was joined to another still counts."""
    while f"merged:{person_id}" in numbers:
        person_id = numbers[f"merged:{person_id}"]
    return person_id


def run(conn: psycopg.Connection, entries: dict | None = None) -> dict:
    entries = entries or load()
    races, numbers = race_ids(conn), roster.load_numbers()
    wrong, applied, added = [], 0, 0
    for entry in entries["candidates"]:
        label = f"{entry.get('name')} in {entry.get('race')}"
        faults = problems(entry, "candidates")
        if entry.get("race") and entry["race"] not in races:
            faults.append("no such race")
        if faults:
            wrong.append(f"{label}: {'; '.join(faults)}")
            continue
        race_id = races[entry["race"]]
        person_id = _in_race(conn, race_id, entry["name"])
        if person_id is None:
            listed = field.Listed(f"{entry['race']}/{entry['name']}", entry["name"], "declared", entry.get("party"), None,
                                  entry["source"])
            person_id, _ = field.find_person(conn, listed, {}, race_id, numbers, scheme="by_hand", by_name=False)
        # A source that lists them later owns the rest of the row; this only makes sure they are there.
        added += conn.execute(
            "insert into race_candidate (race_id, person_id, party_code, is_active, status, status_source) "
            "values (%s, %s, %s, true, 'declared', %s) on conflict (race_id, person_id) do nothing",
            (race_id, person_id, entry.get("party"), entry["source"])).rowcount
        conn.execute("update person set display_name = coalesce(display_name, %s) where id = %s", (entry["name"], person_id))
    for entry in entries["corrections"]:
        label = f"{entry.get('person')} {entry.get('name')}"
        faults = problems(entry)
        person_id = current_number(numbers, entry["person"]) if entry.get("person") else None
        on_file = conn.execute("select full_name, display_name from person where id = %s", (person_id,)).fetchone()
        if on_file is None:
            faults.append("no such person")
        elif not name_tokens(entry.get("name") or "") & name_tokens(*(n or "" for n in on_file)):
            faults.append(f"page {person_id} is {on_file[1] or on_file[0]}")
        if entry.get("race") and entry["race"] not in races:
            faults.append("no such race")
        if faults:
            wrong.append(f"{label}: {'; '.join(faults)}")
            continue
        for key, value in entry["set"].items():
            if key in PERSON:
                applied += conn.execute(f"update person set {key} = %s where id = %s", (value, person_id)).rowcount
                continue
            also = ", withdrew_source = %s" if key == "withdrew" else ""
            changed = conn.execute(
                f"update race_candidate set {key} = %s{also} where race_id = %s and person_id = %s",
                (value, *([entry["source"] if value else None] if also else []), races[entry["race"]], person_id)).rowcount
            if not changed:
                wrong.append(f"{label}: not in race {entry['race']}")
            applied += changed
    if wrong:
        raise SystemExit(f"data/corrections.yaml: {' | '.join(wrong)}")
    if entries["candidates"]:
        roster.PERSON_NUMBERS.write_text(json.dumps(dict(sorted(numbers.items())), indent=0) + "\n")
    return {"corrected": applied, "candidates_added": added}


def _in_race(conn: psycopg.Connection, race_id: int, name: str) -> int | None:
    """Someone already listed in the race under this name."""
    same = [row[0] for row in conn.execute(
        "select p.id, p.first_name, p.last_name from race_candidate rc join person p on p.id = rc.person_id "
        "where rc.race_id = %s", (race_id,)) if field.same_person(name, row[1] or "", row[2])]
    return same[0] if len(same) == 1 else None


def save(kind: str, entry: dict) -> None:
    """Append one entry, keeping the notes at the top of the file."""
    entries = load()
    entries[kind].append(entry)
    notes = "".join(line + "\n" for line in FILE.read_text().splitlines() if line.startswith("#"))
    FILE.write_text(notes + yaml.safe_dump(entries, sort_keys=False, allow_unicode=True, width=120))


def parse(words: list[str]) -> dict:
    """['birth_date=1963-05-14', 'withdrew=true'] as an entry's `set`."""
    values = {}
    for word in words:
        key, mark, value = word.partition("=")
        if not mark:
            raise SystemExit(f"{word}: write it as field=value")
        values[key] = {"true": True, "false": False, "null": None, "": None}.get(value, value)
    return values


def correct(conn: psycopg.Connection, person_id: int, words: list[str], source: str, race: str | None = None,
            note: str | None = None) -> dict:
    on_file = conn.execute("select coalesce(display_name, full_name) from person where id = %s",
                           (current_number(roster.load_numbers(), person_id),)).fetchone()
    if on_file is None:
        raise SystemExit(f"No person {person_id}")
    entry = {"person": person_id, "name": on_file[0], **({"race": race} if race else {}), "set": parse(words),
             "source": source, "added": date.today().isoformat(), **({"note": note} if note else {})}
    result = run(conn, {"corrections": [entry], "candidates": []})      # refuses a bad entry before it is saved
    save("corrections", entry)
    conn.commit()
    return {**entry, **result}


def add_candidate(conn: psycopg.Connection, race: str, name: str, party: str | None, source: str) -> dict:
    entry = {"race": race, "name": name, **({"party": party} if party else {}), "source": source,
             "added": date.today().isoformat()}
    result = run(conn, {"corrections": [], "candidates": [entry]})
    save("candidates", entry)
    conn.commit()
    return {**entry, **result}
