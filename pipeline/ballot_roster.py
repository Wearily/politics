"""Candidates for an office nobody files with the FEC for: governors, and
later other state offices.

The roster is everyone who was on a ballot. Each race's Wikipedia page
reports its primaries and general election in tables that cite the state's
election office; every named line of a contest this project tracks becomes a
candidate. Someone already on file (a member of Congress running for
governor) keeps their page and their votes: they are found by the article
the table links, through the legislators file.
"""
from __future__ import annotations

import psycopg
import requests

from . import elections, field, publish, roster, sources, state_races, wikipedia
from .names import name_tokens

MIN_SHARE = 0.01          # of a contest's votes: below this a line is left off the roster


def candidates(wikitext: str, sort=wikipedia.classify) -> dict[str, dict]:
    """name -> {article, party, share, incumbent}: everyone with a counted
    line in a contest, with the best share they reached and the party they ran
    under. `sort` says which contest a table reports."""
    found: dict[str, dict] = {}
    spelled: dict[frozenset, str] = {}
    for box in wikipedia.parse_boxes(wikitext):
        contest = sort(box)
        if contest is None or not (box.total or any(line.winner for line in box.lines)):
            continue                         # an unopposed candidate has no votes but is still on the ballot
        stage, party = contest
        for line in box.lines:
            share = line.votes / box.total if box.total else 1.0
            if share < MIN_SHARE and not line.winner:
                continue
            # One person under two spellings ("Aaron Guckian", "Aaron C. Guckian") is one line on the roster.
            key = frozenset(name_tokens(line.name))
            name = spelled.setdefault(key, line.name)
            person = found.setdefault(name, {"article": None, "party": None, "share": 0.0, "incumbent": False})
            person["incumbent"] = person["incumbent"] or line.incumbent
            person["article"] = person["article"] or line.article
            person["party"] = person["party"] or party or wikipedia.party_code(line.party)
            person["share"] = max(person["share"], share)
    return found


def run(conn: psycopg.Connection, election: elections.Election, refresh: bool = False) -> dict:
    office = election.office
    # Where the roster comes from FEC registrations, only a race nobody has registered
    # for is filled from its ballot (a territory's delegate, say).
    only_empty = bool(office.fec_office)
    legislators = {member["id"]["wikipedia"]: member for member in sources.legislators()
                   if member["id"].get("wikipedia")}
    numbers = roster.load_numbers()
    report = {"races": 0, "candidates": 0, "already_on_file": [], "pages_missing": [], "races_without_ballots": []}
    # A state legislature's districts share one page for the chamber, cut up once.
    state_office = office.code in state_races.OFFICES
    chamber_pages: dict[str, dict[str, str]] = {}
    for race_id, state, special, district in conn.execute(
            "select id, state, is_special, district from race r where cycle = %s and office = %s "
            "and (not %s or not exists (select 1 from race_candidate rc where rc.race_id = r.id "
            "                           and rc.fec_candidate_id is not null)) order by state",
            (election.cycle, office.code, only_empty)).fetchall():
        address = publish.slug(state, special, district, office.code, election.cycle)
        if state_office:
            title = state_races.page_title(state, office.code, election.cycle, election.spec.get("pages"))
            if title not in chamber_pages:
                try:
                    whole = wikipedia.fetch(title, refresh)
                except requests.RequestException:
                    whole = None
                chamber_pages[title] = state_races.sections(whole) if whole else {}
                if not chamber_pages[title]:
                    report["pages_missing"].append(title)
            text = chamber_pages[title].get(district)
            if not text:
                if chamber_pages[title]:
                    report["races_without_ballots"].append(address)
                continue
        else:
            if district is not None and district != "00":
                continue                 # a House district shares its state's page; only whole-state seats are read here
            title = (wikipedia.house_page_title(state, 1, election.cycle) if district == "00"
                     else wikipedia.page_title(state, special, election.cycle, office.code))
            try:
                text = wikipedia.fetch(title, refresh)
            except requests.RequestException:
                text = None
            if not text:
                report["pages_missing"].append(title)
                continue
        people = candidates(text, state_races.classify if state_office else wikipedia.classify)
        if not people:
            report["races_without_ballots"].append(address)
            continue
        report["races"] += 1
        kept = []
        for name, person in people.items():
            # With no article, the ballot line itself is the person's key: the race and the name as printed.
            article = person["article"]
            ballot_key = f"{election.cycle}/{address}/{name}"
            if state_office:
                # A sitting legislator keeps the page they have: by article, else by seat, name and party.
                person_id, how = state_races.find_candidate(
                    conn, name, person["party"], article, state, office.code, district, ballot_key, numbers,
                    legislators, wikipedia.page_url(title))
                if how.startswith("sitting legislator"):
                    report.setdefault("sitting_legislators", {}).setdefault(how.split(", by ")[1], []).append(f"{name} ({address})")
            else:
                listed = field.Listed(article or ballot_key, name, "declared", person["party"],
                                      None, wikipedia.page_url(title))
                person_id, how = field.find_person(conn, listed, legislators if article else {}, race_id, numbers,
                                                   scheme="wikipedia" if article else "ballot", by_name=False)
            if how != "new" and how != "seen before":
                report["already_on_file"].append(f"{name} ({address})")
            kept.append(person_id)
            conn.execute("update person set display_name = coalesce(display_name, %s) where id = %s", (name, person_id))
            conn.execute(
                "insert into race_candidate (race_id, person_id, party_code, is_active, incumbency) "
                "values (%s, %s, %s, true, %s) on conflict (race_id, person_id) do update set "
                "party_code = excluded.party_code, is_active = true, "
                "incumbency = coalesce(excluded.incumbency, race_candidate.incumbency)",
                (race_id, person_id, person["party"], "incumbent" if person["incumbent"] else None))
        report["candidates"] += len(kept)
        conn.execute("delete from race_candidate where race_id = %s and not person_id = any(%s)", (race_id, kept))
    # A state holds its primaries for every office on one day, so the date
    # comes from the state's race for Congress in the same year.
    report["primary_dates_from_congress_races"] = conn.execute(
        """
        update contest c set held_on = known.held_on, date_source = 'same day as the state''s primary for Congress'
        from race r, (select r2.state, c2.stage, max(c2.held_on) as held_on from contest c2 join race r2 on r2.id = c2.race_id
                      where r2.cycle = %s and r2.office in ('us_senate', 'us_house') and not r2.is_special
                        and c2.held_on is not null and c2.stage in ('primary', 'primary_runoff')
                      group by 1, 2 having count(distinct c2.held_on) = 1) known
        where r.id = c.race_id and r.cycle = %s and r.office = %s and c.held_on is null
          and known.state = r.state and known.stage = c.stage
        """, (election.cycle, election.cycle, office.code)).rowcount
    roster.save_numbers(conn, numbers)
    conn.commit()
    report["pages_not_refreshed"] = list(wikipedia.NOT_REFRESHED)
    return report
