"""Writes the finished files the website reads: an index of races and one
file per race. See docs/3-features.md, section 3.1.

Only facts with a source go in. Anything not known yet (ballot status,
results, positions) is left out, and the page says it is missing.
"""

import json
import re
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import psycopg

NON_VOTING = {"DC", "AS", "GU", "MP", "VI", "PR"}

OUT = Path(__file__).resolve().parent.parent / "web" / "public" / "data"

PARTY_NAMES = {
    "DEM": "Democrat", "DFL": "Democrat", "REP": "Republican", "IND": "Independent",
    "LIB": "Libertarian", "GRE": "Green", "CON": "Constitution", "FWD": "Forward",
    "NPA": "No party", "NNE": "No party", "UNK": "Party not listed", "OTH": "Other party",
}
PARTY_CODES = {"Democrat": "DEM", "Republican": "REP", "Independent": "IND"}      # as the list of members writes them
OFFICE_NAMES = {"us_senate": "U.S. Senator", "us_house": "U.S. Representative", "governor": "Governor",
                "state_senate": "State Senator", "state_house": "State Representative"}


OFFICE_SHORT = {"us_senate": "senate", "us_house": "house", "us_president": "president", "governor": "governor",
                "state_senate": "state-senate", "state_house": "state-house"}
PUBLISHED_OFFICES = tuple(OFFICE_SHORT)
# One district of a state legislature. There are thousands of these, so they are listed with
# their legislature (legislature/<state>.json) and not in the site-wide list of races.
STATE_OFFICES = {"state_senate": "upper", "state_house": "lower"}


FIRST_CYCLE = 2026          # its races have no year in their addresses: they came first


def slug(state: str, special: bool, district: str | None = None, office: str | None = None,
         cycle: int | None = None) -> str:
    """'tx' for a Senate seat, 'tx-07' for a House district, 'wy-al' where the
    state is one district, 'president-2028' for the presidency, 'tx-gov' for a
    governor, 'tx-sd-007' and 'tx-hd-007' for a state senate and a state house district.
    Every cycle after the first adds its year: 'tx-07-2028'."""
    if cycle and cycle != FIRST_CYCLE and office != "us_president":
        return f"{slug(state, special, district, office)}-{cycle}"
    if office in STATE_OFFICES:
        return f"{state.lower()}-{'sd' if office == 'state_senate' else 'hd'}-{district}" + ("-special" if special else "")
    if office == "us_president":
        return f"president-{cycle}"
    if office == "governor":
        return f"{state.lower()}-gov"
    seat = "" if district is None else "-al" if district == "00" else f"-{district}"
    return state.lower() + seat + ("-special" if special else "")


def _left(end, today) -> int | None:
    """The year someone left an office; None while they still hold it."""
    return end.year if end and end <= today else None


def last_office(conn: psycopg.Connection, person_id: int, today) -> dict | None:
    row = conn.execute(
        "select office, state, start_date, end_date, source, title from office_term where person_id = %s "
        "order by coalesce(end_date, 'infinity') desc, start_date desc limit 1", (person_id,)).fetchone()
    if not row:
        return None
    first = conn.execute("select min(start_date) from office_term where person_id = %s and office = %s "
                         "and title is not distinct from %s", (person_id, row[0], row[5])).fetchone()[0]
    # an office outside the fixed kinds (attorney general, mayor) carries its own title
    return {"title": row[5] or OFFICE_NAMES.get(row[0], row[0]), "state": row[1],
            # a list of sitting members says who holds a seat, not since when
            "from": None if row[4] == "open_states" else first.year, "to": _left(row[3], today)}


def positions(conn: psycopg.Connection, person_id: int) -> dict:
    """axis id -> {"record": [value, confidence], "stated": [...]}, the shape
    the matching code takes. Empty until the scoring stages have run."""
    found: dict[str, dict] = {}
    for axis_id, kind, value, confidence in conn.execute(
            "select axis_id, kind, value, confidence from position where person_id = %s order by axis_id, kind",
            (person_id,)):
        found.setdefault(axis_id, {})[kind] = [round(float(value), 3), round(float(confidence), 3)]
    return found


EVIDENCE_SHOWN = 4


def stands(conn: psycopg.Connection, person_id: int) -> list[dict]:
    """Per issue: where the candidate stands by record and by their own words,
    with the newest few votes, bills and quotes each one rests on."""
    found: dict[str, dict] = {}
    for axis_id, kind, value, confidence, count in conn.execute(
            "select axis_id, kind, value, confidence, evidence_count from position where person_id = %s "
            "order by axis_id, kind", (person_id,)):
        found.setdefault(axis_id, {"axis": axis_id, "evidence": []})[kind] = {
            "value": round(float(value), 3), "confidence": round(float(confidence), 3), "count": count}
    rows = conn.execute(
        """
        select * from (
          select e.axis_id, e.kind, e.source_type, e.value, e.dated,
                 coalesce(b.title, rc.as_voted->>'title', vb.title, rc.description) as title,
                 coalesce(b.number, vb.number) as number,
                 coalesce(rc.source_url, b.source_url) as url,
                 case when rc.vote_type = 'against' then case vc.vote when 'yea' then 'kill' when 'nay' then 'keep' end
                      else vc.vote end as vote, e.quote, d.url as page, d.kind as page_kind,
                 row_number() over (partition by e.axis_id, e.kind
                                    order by e.dated desc nulls last, rc.chamber, rc.number desc nulls last,
                                             coalesce(b.number, vb.number), e.value, e.quote) as place
          from evidence e
          left join roll_call rc on rc.id = e.roll_call_id
          left join bill vb on vb.id = rc.bill_id
          left join vote_cast vc on vc.roll_call_id = rc.id and vc.person_id = e.person_id
          left join bill b on b.id = e.bill_id
          left join passage p on p.id = e.passage_id
          left join source_document d on d.id = p.document_id
          where e.person_id = %s and e.scored) ranked
        where place <= %s order by axis_id, kind, place
        """, (person_id, EVIDENCE_SHOWN)).fetchall()
    for axis_id, kind, source, value, dated, title, number, url, vote, quote, page, page_kind, _ in rows:
        if axis_id not in found or kind not in found[axis_id]:
            continue
        item = {"kind": kind, "type": source, "value": round(float(value), 2),
                "date": dated.isoformat() if dated else None}
        if source == "passage":
            item |= {"quote": quote, "url": page, "reported": page_kind == "other",
                     **({"floor": True} if page_kind == "floor_statement" else {})}
        else:
            item |= {"title": title, "bill": bill_label(number) if number else None, "url": url, "vote": vote}
        found[axis_id]["evidence"].append(item)
    return list(found.values())


def holder(conn: psycopg.Connection, race_id: int) -> dict | None:
    """Who holds the seat now and what they have said about running, for a race still years off."""
    row = conn.execute(
        "select p.id, coalesce(p.display_name, p.full_name), r.holder_plans, r.holder_source, rc.party_code "
        "from race r join person p on p.id = r.holder_id "
        "left join race_candidate rc on rc.race_id = r.id and rc.person_id = p.id where r.id = %s", (race_id,)).fetchone()
    return dict(zip(("id", "name", "plans", "source", "party"), row)) if row else None


def race_file(conn: psycopg.Connection, race: tuple, today) -> dict:
    (race_id, state, special, name, primary_type, primary_method, general_method,
     primary_runoff, general_runoff, verified, office, district, cycle) = race
    from .polls import for_race          # here, not at the top: these modules read this one
    from . import race_issues
    contests = conn.execute(
        "select stage, party, held_on from contest where race_id = %s order by held_on nulls last, party",
        (race_id,)).fetchall()
    primary = next((held for stage, _, held in contests if stage == "primary" and held), None)
    general = next((held for stage, _, held in contests if stage == "general" and held), None)
    votes = dict(conn.execute(
        "select vc.person_id, count(*) from vote_cast vc join race_candidate rc on rc.person_id = vc.person_id "
        "where rc.race_id = %s group by 1", (race_id,)).fetchall())
    # How far each person got: their last contest, in order of the calendar.
    reached: dict[int, dict] = {}
    ballots: dict[int, list[str]] = {}       # every contest the person was on the ballot for
    for person_id, stage, party, ballot_votes, share, outcome in conn.execute(
            """
            select cd.person_id, c.stage, c.party, cd.votes, cd.vote_share, cd.outcome
            from candidacy cd join contest c on c.id = cd.contest_id where c.race_id = %s
            order by array_position(array['primary', 'primary_runoff', 'general', 'general_runoff'], c.stage)
            """, (race_id,)):
        ballots.setdefault(person_id, []).append(f"{stage}:{party or ''}")
        reached[person_id] = {"stage": stage, "party": party, "votes": ballot_votes,
                              "share": float(share) if share is not None else None, "outcome": outcome}
    candidates = []
    for role, person_id, full_name, display_name, photo, website, party, incumbency, receipts, born, withdrew, status, status_source in conn.execute(
            """
            select p.role_note, p.id, p.full_name, p.display_name, p.photo_url, coalesce(p.campaign_website, p.website),
                   -- a filing that names no party: the one the roster of the office they hold now gives
                   coalesce(nullif(rc.party_code, 'UNK'), (
                       select case t.party when 'Republican' then 'REP' when 'Democrat' then 'DEM' when 'Independent' then 'IND' else t.party end
                       from office_term t where t.person_id = p.id and t.party is not null
                       and (t.is_current or (t.source = 'congress-legislators' and t.end_date > current_date))
                       order by t.start_date desc limit 1), rc.party_code),
                   rc.incumbency,
                   coalesce((select f.total_receipts from finance_summary f where f.race_id = rc.race_id and f.person_id = rc.person_id), rc.receipts),
                   p.birth_date, rc.withdrew, rc.status, rc.status_source
            from race_candidate rc join person p on p.id = rc.person_id
            where rc.race_id = %s and (rc.is_active or rc.withdrew)
            order by 9 desc nulls last, p.last_name
            """, (race_id,)):
        candidates.append({
            "id": person_id,
            "name": display_name or full_name,
            "party": party,
            "party_name": PARTY_NAMES.get(party, party or "Party not listed"),
            "incumbent": incumbency == "incumbent",
            "photo": photo,
            "website": website,
            "raised": round(float(receipts)) if receipts is not None else None,
            "office": last_office(conn, person_id, today),
            "votes_on_record": votes.get(person_id, 0),
            "positions": positions(conn, person_id),
            "reached": reached.get(person_id),
            "ballots": ballots.get(person_id, []),
            "withdrew": withdrew,
            # declared / exploring / interested, for someone listed before they registered
            "status": status,
            "status_source": status_source,
            "role": role,
            # age on the day this file was made
            "age": born and today.year - born.year - ((today.month, today.day) < (born.month, born.day)),
            "money": money_summary(conn, race_id, person_id),
        })
    # Whoever went furthest comes first; people who never reached a ballot keep the money order.
    stage_rank = {"general_runoff": 0, "general": 1, "primary_runoff": 2, "primary": 3}
    candidates.sort(key=lambda c: (stage_rank[c["reached"]["stage"]], -(c["reached"]["votes"] or 0)) if c["reached"]
                    else (9, not c["incumbent"], ("declared", "undecided", "exploring", "interested", None).index(c["status"])))
    return {
        "id": slug(state, special, district, office, cycle), "state": state, "name": name, "special": special,
        "office": OFFICE_SHORT[office], "district": district, "cycle": cycle,
        # a delegate sits and speaks in the House but has no vote on the floor
        "nonvoting": office == "us_house" and state in NON_VOTING,
        "holder": holder(conn, race_id),
        "dates": {"primary": primary and primary.isoformat(),
                  "primary_runoff": primary_runoff and primary_runoff.isoformat(),
                  "general": general and general.isoformat(),
                  "general_runoff": general_runoff and general_runoff.isoformat()},
        # how many are elected at once: more than one in some state legislative districts
        "seats": conn.execute("select seats from race where id = %s", (race_id,)).fetchone()[0],
        "rules": {"primary_type": primary_type, "primary_method": primary_method,
                  "general_method": general_method, "verified": verified,
                  # the automatic cross-check: weaker than a person reading the state's own rules
                  **dict(zip(("check", "check_basis"), conn.execute(
                      "select rules_check, rules_check_basis from race where id = %s", (race_id,)).fetchone()))},
        # A race is "held" once its last scheduled date has passed. Results are a separate feed.
        "held": bool(general and (general_runoff or general) < today),
        "results": None,
        "polls": for_race(conn, race_id),
        # issues that matter in this race only, once two candidates are placed on them
        "issues": race_issues.for_race(conn, race_id),
        # True while this race's positions come from a trial run rather than the full pipeline.
        "positions_trial": conn.execute(
            """
            select exists (select 1 from evidence e join race_candidate rc on rc.person_id = e.person_id
                           where rc.race_id = %s)
               and (exists (select 1 from bill where labelled_with like 'pilot%%')
                    or exists (select 1 from evidence where extractor_version like 'pilot%%'))
            """, (race_id,)).fetchone()[0],
        "candidates": candidates,
    }


BILL_PREFIX = {"hr": "H.R.", "s": "S.", "hjres": "H.J.Res.", "sjres": "S.J.Res.", "hconres": "H.Con.Res.",
               "sconres": "S.Con.Res.", "hres": "H.Res.", "sres": "S.Res.", "treatydoc": "Treaty Doc."}
VOTE_TYPES = ("passage", "against", "cloture", "amendment")       # votes about a bill's content
VOTES_SHOWN = 20


def bill_label(number: str) -> str:
    if " " in number:               # a state's own numbering, already written out: "HB 4128"
        return number
    kind = number.rstrip("0123456789")
    return f"{BILL_PREFIX.get(kind, kind.upper())} {number[len(kind):]}"


def summary_excerpt(summary: str | None, title: str | None, limit: int = 260) -> str | None:
    """The opening of the official summary, cut at a word. The first line of a
    summary usually repeats the title, so it is skipped."""
    if not summary:
        return None
    lines = [line.strip() for line in summary.splitlines() if line.strip()]
    if len(lines) > 1 and title and lines[0].lower().rstrip(".") == title.lower().rstrip("."):
        lines = lines[1:]
    text = " ".join(" ".join(lines).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


ROLE_ORDER = {"main_purpose": 0, "major_part": 1, "rider": 2}


def plain_summary(kind: str | None, parts: list | None, partial: bool = False) -> dict | None:
    """What a bill does, split into its main purpose, its other large parts and
    what rides along with it, so a reader sees more than the title's claim.
    `kind` says when it is a package of unrelated measures, or not policy at all."""
    if not kind or not parts:
        return None
    parts = sorted(parts, key=lambda part: ROLE_ORDER[part[0]])       # stable: the reader's order within a role
    return {"kind": kind,
            # the official summary was too long to read whole: this covers its first part
            "partial": partial,
            "does": [text for role, text in parts if role != "rider"],
            "also": [text for role, text in parts if role == "rider"]}


KEY_VOTES = 12                # votes with the debate read, listed first on a person's page
SAME_BILL = 5
ADDED_SHOWN = 6


def vote_file(chamber: str, congress: str, session: int | None, number: int | None) -> str:
    """The name of an explained vote's own file: h119-2-280."""
    return f"{'h' if chamber == 'us_house' else 's'}{congress}-{session}-{number}"


def explained_votes(conn: psycopg.Connection) -> int:
    """One file per vote whose debate has been read. The words are the
    members' own; fetched only when a reader opens the vote."""
    folder = OUT / "votes"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    count = 0
    for chamber, congress, session, number, reading, debates in conn.execute(
            """
            select rc.chamber, rc.session, rc.clerk_session, rc.clerk_number, r.reading,
                   (select coalesce(json_agg(d.url order by jsonb_array_length(d.speakers) desc), '[]') from floor_debate d where d.roll_call_id = rc.id)
            from vote_reason r join roll_call rc on rc.id = r.roll_call_id
            """):
        (folder / f"{vote_file(chamber, congress, session, number)}.json").write_text(
            json.dumps({**{k: reading[k] for k in ("about", "yes", "no")}, "debate": debates[:1]}, ensure_ascii=False) + "\n")
        count += 1
    return count


def changed_since(change: dict | None) -> dict | None:
    """What the summary of a bill leaves out: sections added after it was written."""
    if not change or not (change["added"] or change["replaced"]):
        return None
    return {"added": change["added"][:ADDED_SHOWN], "more": max(change["added_total"] - ADDED_SHOWN, 0),
            "replaced": change["replaced"], "text": change["text_url"]}


@lru_cache(maxsize=1)
def related_votes(conn: psycopg.Connection) -> dict[int, list[dict]]:
    """For each final vote in Congress, the other votes on the same bill, on
    another version of it under the same title, or on one a reading says was
    offered alongside it. The same for everybody, so worked out once."""
    others: dict[int, list[dict]] = {}
    for vote_id, other_id, held, chamber, vote_type, bill, title, yeas, nays, source in conn.execute(
            """
            with v as (
              select rc.id, rc.bill_id, rc.number, rc.held_on, rc.chamber, rc.vote_type, rc.yeas, rc.nays, rc.source_url,
                     b.session, b.number as bill, lower(b.title) as named, coalesce(rc.as_voted->>'title', b.title) as title,
                     rc.as_voted->>'title' as then_named, coalesce((rc.as_voted->>'different')::boolean, false) as different
              from roll_call rc join bill b on b.id = rc.bill_id
              where b.jurisdiction = 'us' and rc.vote_type in ('passage', 'cloture')),
            pairs as (
              select a.id, o.id as other from v a join v o on o.bill_id = a.bill_id
              union select a.id, o.id from v a join v o on o.session = a.session and o.named = a.named
              union select a.id, o.id from v a join vote_reason r on r.roll_call_id = a.id
                cross join jsonb_array_elements_text(coalesce(r.reading->'see_also', '[]')) s(key)
                join v o on s.key = 'us/' || o.session || '/' || o.bill)
            select a.id, o.id, o.held_on, o.chamber, o.vote_type, o.bill, o.title, o.yeas, o.nays, o.source_url
            from pairs p join v a on a.id = p.id join v o on o.id = p.other
            where a.id <> o.id
              -- a number used for two bills is not two votes on one
              and (not a.different and not o.different or a.then_named = o.then_named)
            order by o.held_on desc, o.number desc
            """):
        others.setdefault(vote_id, []).append({
            "id": other_id, "date": held.isoformat(), "chamber": "Senate" if chamber == "us_senate" else "House", "type": vote_type,
            "bill": bill_label(bill), "title": title, "yeas": yeas, "nays": nays, "source": source})
    return others


def same_bill(conn: psycopg.Connection, person_id: int, vote_ids: list[int]) -> dict[int, list[dict]]:
    """How this person voted the other times (related_votes)."""
    related = related_votes(conn)
    wanted = {other["id"] for vote_id in vote_ids for other in related.get(vote_id, [])}
    if not wanted:
        return {}
    cast = dict(conn.execute("select roll_call_id, vote from vote_cast where person_id = %s and roll_call_id = any(%s) "
                             "and vote in ('yea', 'nay')", (person_id, list(wanted))))
    found = {vote_id: [{**{k: v for k, v in other.items() if k != "id"}, "vote": cast[other["id"]]}
                       for other in related.get(vote_id, []) if other["id"] in cast][:SAME_BILL] for vote_id in vote_ids}
    return {vote_id: others for vote_id, others in found.items() if others}


def vote_rows(conn: psycopg.Connection, person_id: int, only_breaks: bool = False, explained: bool = False) -> list[dict]:
    from .statehouse import chamber_name, known
    legislatures = known()
    rows = conn.execute(
        f"""
        select rc.held_on, rc.chamber, rc.question, rc.vote_type, rc.description, rc.result, rc.yeas, rc.nays,
               rc.party_split, rc.source_url, vc.vote, vc.broke_with_party,
               b.number, coalesce(rc.as_voted->>'title', b.title),
               case when rc.as_voted is null or rc.as_voted->>'different' = 'false' then b.summary else rc.as_voted->>'summary' end,
               b.source_url, case when rc.as_voted->>'different' = 'true' then null else b.policy_area end,
               -- a state bill's one provision is only its title or official text, which is shown as such
               case when rc.as_voted->>'different' = 'true' or b.jurisdiction <> 'us' then null else coalesce(b.label_kind, b.plain_reading->>'kind') end,
               case when rc.as_voted->>'different' = 'true' then null else coalesce((select json_agg(json_build_array(p.role, p.summary) order by p.position)
                         from bill_provision p where p.bill_id = b.id),
                        (select json_agg(json_build_array(part->>'role', part->>'summary'))
                         from jsonb_array_elements(b.plain_reading->'provisions') part)) end,
               coalesce((b.plain_reading->>'cut_short')::boolean, false),
               a.kind, a.number, a.purpose, a.sponsor_name, a.sponsor_person = vc.person_id,
               rc.id, rc.session, rc.clerk_session, rc.clerk_number, rc.text_change, r.reading->>'headline',
               (select d.url from floor_debate d where d.roll_call_id = rc.id and exists (
                    select 1 from person_external_id x where x.person_id = vc.person_id and x.scheme = 'bioguide'
                      and d.speakers @> jsonb_build_array(jsonb_build_object('bioguide', x.value)))
                order by jsonb_array_length(d.speakers) desc limit 1)
        from vote_cast vc join roll_call rc on rc.id = vc.roll_call_id
        left join bill b on b.id = rc.bill_id
        left join amendment a on a.id = rc.amendment_id
        left join vote_reason r on r.roll_call_id = rc.id
        where vc.person_id = %s and vc.vote in ('yea', 'nay') and rc.vote_type = any(%s) and not rc.in_committee
          {"and vc.broke_with_party" if only_breaks else ""}
          {"and r.roll_call_id is not null" if explained else ""}
        order by rc.held_on desc, rc.number desc limit %s
        """, (person_id, list(VOTE_TYPES), KEY_VOTES if explained else VOTES_SHOWN)).fetchall()
    others = same_bill(conn, person_id, [row[25] for row in rows])
    return [{
        "date": held.isoformat(), "chamber": chamber_name(chamber, legislatures),
        "question": question, "type": vote_type, "vote": vote, "broke_with_party": bool(broke),
        "result": result, "yeas": yeas, "nays": nays, "split": split,
        "source": source,
        "bill": bill_label(number) if number else None,
        "title": title or description,
        "summary": summary_excerpt(summary, title),
        # The AI reader's account of what the bill does, part by part, where it has been read.
        "plain": plain_summary(kind, parts, partial),
        "bill_source": bill_source, "area": area,
        # For an amendment vote: what the amendment itself was for.
        "amendment": {"label": f"{'S.Amdt.' if a_kind == 'SAMDT' else 'H.Amdt.'} {a_number}",
                      "purpose": a_purpose, "sponsor": a_sponsor, "own": bool(a_own)} if a_number
                     else ({"label": None, "purpose": description, "sponsor": None, "own": False}
                           if vote_type == "amendment" and description and title else None),
        # Only where there is something to say, to keep the files small.
        **({"changed": change} if (change := changed_since(text_change)) else {}),
        **({"others": others[vote_id]} if vote_id in others and vote_type != "amendment" else {}),
        **({"headline": headline, "file": vote_file(chamber, congress, session, clerk)} if headline else {}),
        **({"spoke": spoke} if spoke else {}),
    } for (held, chamber, question, vote_type, description, result, yeas, nays, split, source, vote, broke,
           number, title, summary, bill_source, area, kind, parts, partial, a_kind, a_number, a_purpose, a_sponsor, a_own,
           vote_id, congress, session, clerk, text_change, headline, spoke) in rows]


KEEP_CAPITALS = {"AIPAC", "ACLU", "AFSCME", "NARAL", "IBEW", "USAA", "AFLAC"}
SMALL_WORDS = {"of", "for", "the", "and", "to", "in", "on", "a", "an"}


def tidy_name(name: str) -> str:
    """FEC names come in capitals. Words are set in ordinary case; very short
    ones and ones without a vowel are left alone because they are usually
    initials (PAC, AFL, DSCC)."""
    words = []
    for index, word in enumerate(name.split()):
        if word.lower() in SMALL_WORDS and index:
            words.append(word.lower())
        elif word.isupper() and word not in KEEP_CAPITALS and len(word) > 3 and re.search(r"[AEIOUY]", word):
            words.append("-".join(part.capitalize() for part in word.split("-")))
        else:
            words.append(word)
    return " ".join(words)


def money_summary(conn: psycopg.Connection, race_id: int, person_id: int) -> dict | None:
    """The campaign's own totals by kind of source."""
    row = conn.execute(
        "select as_of, total_receipts, individual_small, individual_large, committees, party, candidate_self, "
        "transfers, other, large_in_state, large_out_state, individual_earlier, since_year from finance_summary where race_id = %s and person_id = %s",
        (race_id, person_id)).fetchone()
    if row is None:
        return None
    keys = ("small", "large", "committees", "party", "self", "transfers", "other")
    in_state, out_state = row[9], row[10]
    return {"as_of": row[0] and row[0].isoformat(), "total": round(float(row[1])),
            "sources": {**{key: round(float(value)) for key, value in zip(keys, row[2:9])},
                        # individuals in earlier years, which the FEC's summary does not split by size
                        "earlier": round(float(row[11]))},
            "since": row[12],
            "large_in_state_share": round(float(in_state / (in_state + out_state)), 3)
            if in_state is not None and in_state + out_state > 0 else None}


def money_detail(conn: psycopg.Connection, race_id: int, person_id: int) -> dict | None:
    """Everything the money section of a candidate page shows."""
    from .money import CATEGORIES
    summary = money_summary(conn, race_id, person_id)
    key = (race_id, person_id)
    groups = [{"category": category, "label": CATEGORIES[category], "amount": round(float(amount)), "count": count}
              for category, amount, count in conn.execute(
                  "select category, sum(amount), count(*) from committee_gift where race_id = %s and person_id = %s "
                  "group by 1 order by 2 desc", key)]
    givers = [{"name": tidy_name(name), "org": org and org.strip().upper() != "NONE" and tidy_name(org) or None, "label": CATEGORIES[category][:-1],
               "amount": round(float(amount))}
              for name, org, category, amount in conn.execute(
                  "select committee_name, connected_org, category, amount from committee_gift "
                  "where race_id = %s and person_id = %s order by amount desc, committee_name limit 10", key)]
    totals = {(supports, coordinated): round(float(amount)) for supports, coordinated, amount in conn.execute(
        "select supports, coordinated, sum(amount) from outside_spending where race_id = %s and person_id = %s "
        "group by 1, 2", key)}
    spenders = [{"name": tidy_name(name), "label": CATEGORIES[category][:-1], "supports": supports,
                 "coordinated": coordinated, "amount": round(float(amount))}
                for name, category, supports, coordinated, amount in conn.execute(
                    "select spender_name, category, supports, coordinated, amount from outside_spending "
                    "where race_id = %s and person_id = %s order by amount desc limit 10", key)]
    employers = [{"name": tidy_name(name), "amount": round(float(amount)), "donors": donors}
                 for name, amount, donors in conn.execute(
                     "select employer, amount, donors from donor_employer where race_id = %s and person_id = %s "
                     "order by amount desc limit 10", key)]
    if summary is None and not givers and not spenders:
        return None
    return {"summary": summary, "pac_groups": groups, "pac_givers": givers,
            "outside": {"for": totals.get((True, False), 0), "against": totals.get((False, False), 0),
                        "party_with_campaign": totals.get((True, True), 0), "spenders": spenders},
            "employers": employers}


def race_ref(race: dict, person: dict) -> dict:
    """One race as it appears on a person's page."""
    return {"id": race["id"], "state": race["state"], "special": race["special"], "office": race["office"],
            "district": race["district"], "cycle": race["cycle"], "party": person["party"],
            "party_name": person["party_name"], "raised": person["raised"], "reached": person["reached"],
            "withdrew": person["withdrew"], "status": person.get("status")}


SPONSORED_SHOWN = 8
DESK_SHOWN = 25                         # of each: bills signed, bills vetoed


def seat(conn: psycopg.Connection, person_id: int) -> dict | None:
    """The state legislature seat someone holds now."""
    from .statehouse import chamber_name
    row = conn.execute(
        "select state, office, district, party from office_term where person_id = %s and is_current "
        "and office in ('state_senate', 'state_house') limit 1", (person_id,)).fetchone()
    if not row:
        return None
    side = "upper" if row[1] == "state_senate" else "lower"
    return {"state": row[0], "chamber": side, "chamber_name": chamber_name(f"{row[0].lower()}:{side}"),
            "district": row[2], "party": row[3]}


def sponsored(conn: psycopg.Connection, person_id: int) -> dict | None:
    """State bills the person introduced as a lead sponsor: how many, and the newest."""
    count = conn.execute(
        "select count(*) from bill_sponsor s join bill b on b.id = s.bill_id "
        "where s.person_id = %s and s.role = 'sponsor' and b.jurisdiction <> 'us'", (person_id,)).fetchone()[0]
    if not count:
        return None
    return {"count": count, "bills": [
        {"bill": number, "title": title, "date": introduced and introduced.isoformat(), "url": url}
        for number, title, introduced, url in conn.execute(
            "select b.number, b.title, b.introduced_on, b.source_url from bill_sponsor s join bill b on b.id = s.bill_id "
            "where s.person_id = %s and s.role = 'sponsor' and b.jurisdiction <> 'us' "
            "order by b.introduced_on desc nulls last, b.number limit %s", (person_id, SPONSORED_SHOWN))]}


def desk(conn: psycopg.Connection, person_id: int) -> dict | None:
    """Bills they signed and vetoed as governor: how many, and the newest of each."""
    counts = dict(conn.execute("select action, count(*) from governor_action where person_id = %s group by action", (person_id,)).fetchall())
    if not counts:
        return None
    first, last, overridden = conn.execute(
        "select min(acted_on), max(acted_on), count(*) filter (where overridden) from governor_action where person_id = %s",
        (person_id,)).fetchone()
    newest = {action: [
        {"bill": number, "title": title, "date": day.isoformat(), "url": url, **({"overridden": True} if undone else {})}
        for number, title, day, url, undone in conn.execute(
            "select b.number, b.title, g.acted_on, b.source_url, g.overridden from governor_action g join bill b on b.id = g.bill_id "
            "where g.person_id = %s and g.action = %s order by g.acted_on desc, b.number limit %s", (person_id, action, DESK_SHOWN))]
        for action in ("vetoed", "signed")}
    return {"signed": counts.get("signed", 0), "vetoed": counts.get("vetoed", 0), "overridden": overridden,
            "from": first.isoformat(), "to": last.isoformat(), "newest": newest}


def district_number(district: str | None) -> str | None:
    """'007' -> '7', '001a' -> '1A': a state district as the legislature writes it."""
    district = re.sub(r"-p\d$", "", district or "") or None          # both of a district's positions are its seats
    if district and district.isdigit():
        return str(int(district))
    split = re.fullmatch(r"0*(\d+)([a-z])", district or "")
    return split.group(1) + split.group(2).upper() if split else district


def holds_seat(held: list[tuple[str, str, str | None]], race: dict) -> bool:
    """Whether one of the offices someone holds now, as (office, state, district),
    is the seat this race fills."""
    bare = lambda district: re.sub(r"[^a-z0-9]", "", (district_number(district) or "").lower())
    fills = {"senate": "us_senate", "house": "us_house"}.get(race["office"], (race["office"] or "").replace("-", "_"))
    return any(office == fills and state == race["state"]
               and (office in ("us_senate", "governor") or bare(district) == bare(race["district"]))
               for office, state, district in held)


def race_for_seat(races: list[dict], person_id: int) -> str | None:
    """The election a member's card links to: the newest for their district.
    Where a district holds one for each of its positions, the one the member
    stood in; with none of them theirs, there is no telling which is their seat."""
    newest = [race for race in races if race["cycle"] == races[-1]["cycle"] and race["special"] == races[-1]["special"]]
    if len(newest) == 1:
        return newest[0]["id"]
    return next((race["id"] for race in newest if person_id in race["people"]), None)


def legislature_files(conn: psycopg.Connection, today, entries: dict[int, list[tuple]],
                      state_races: dict[tuple[str, str], list[dict]], pages: list[tuple]) -> list[dict]:
    """One file per state legislature the site covers. Adds a page for every
    member who has none yet from a race. Returns the index of legislatures.
    `state_races` are the races for seats in each chamber, by (state, chamber):
    they are listed here, each district's with the member who holds it."""
    from . import statehouse
    folder = OUT / "legislature"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    index = []
    for state, spec in statehouse.known().items():
        rows = conn.execute(
            """
            select p.id, coalesce(p.display_name, p.full_name), t.party, t.office, t.district, p.photo_url, p.website,
                   p.birth_date, p.last_name,
                   tally.votes, tally.counted, tally.breaks
            from office_term t join person p on p.id = t.person_id
            cross join lateral (
              select count(*) filter (where vote in ('yea', 'nay')) votes, count(broke_with_party) counted,
                     count(*) filter (where broke_with_party) breaks
              from floor_vote where person_id = p.id) tally
            where t.is_current and t.source = 'open_states' and t.state = %s
            """, (state.upper(),)).fetchall()
        if not rows:
            continue
        # The newest race for each district: the one a member's card links to.
        seat_race: dict[tuple[str, str], list[dict]] = {}
        for side in ("upper", "lower"):
            for item in sorted(state_races.get((state.upper(), side), []), key=lambda r: (r["cycle"], not r["special"])):
                seat_race.setdefault((side, item["district"]), []).append(item)
        chambers = {"upper": [], "lower": []}
        for person_id, name, party, office, district, photo, website, born, last, votes, counted, breaks in rows:
            side = "upper" if office == "state_senate" else "lower"
            chambers[side].append({
                "id": person_id, "name": name, "sort": last, "party": party,
                "party_name": PARTY_NAMES.get(party, party or "Party not listed"), "district": district, "photo": photo,
                # the election for this seat, where the site has one
                "race": race_for_seat(seat_race.get((side, district), []), person_id),
                "votes": votes, "with_party": round(1 - breaks / counted, 3) if counted else None})
            if person_id not in entries:
                person = {"id": person_id, "name": name, "party": party,
                          "party_name": PARTY_NAMES.get(party, party or "Party not listed"), "incumbent": True,
                          "photo": photo, "website": website, "raised": None, "reached": None,
                          "age": born and today.year - born.year - ((today.month, today.day) < (born.month, born.day)),
                          "positions": positions(conn, person_id)}
                pages.append((person, None, today, 0))
        natural = lambda member: (int(member["district"]) if member["district"].isdigit() else 9999, member["district"])
        roll_calls, first, last_day = conn.execute(
            "select count(*), min(held_on), max(held_on) from roll_call where chamber like %s", (f"{state}:%",)).fetchone()
        session = statehouse.session_of(state, spec)
        data = {"state": state.upper(), "name": spec["name"], "session": session,
                "roll_calls": roll_calls, "from": first and first.isoformat(), "to": last_day and last_day.isoformat(),
                # False while the first download of the session is still under way
                "complete": bool(session) and statehouse.complete(state, session),
                "bills": conn.execute("select count(*) from bill where jurisdiction = %s", (state,)).fetchone()[0],
                "chambers": [{"key": side, "name": spec.get(side, "Senate" if side == "upper" else "House"),
                              "members": sorted(members, key=natural),
                              "races": [{k: v for k, v in race.items() if k != "people"}
                                        for race in sorted(state_races.get((state.upper(), side), []), key=natural)]}
                             for side, members in chambers.items() if members]}
        (folder / f"{state}.json").write_text(json.dumps(data, indent=1) + "\n")
        index.append({"state": state.upper(), "name": spec["name"], "members": len(rows), "roll_calls": roll_calls})
    return index


MEASURED = 50                            # votes somebody needs to count toward what is typical


@lru_cache(maxsize=1)
def typical_missed(conn: psycopg.Connection) -> dict[str, float]:
    """The share of votes the member in the middle misses, by chamber. A chamber
    whose journal hardly ever lists anybody as absent does not keep track, and is left out."""
    return {chamber: float(middle) for chamber, middle, absent in conn.execute(
        """
        select chamber, percentile_cont(0.5) within group (order by absent::float / listed), sum(absent)::float / sum(listed)
        from (select chamber, person_id, count(*) listed, count(*) filter (where vote = 'absent') absent
              from floor_vote group by 1, 2 having count(*) >= %s) each_member
        group by chamber
        """, (MEASURED,)) if absent >= 0.001}


def missed(conn: psycopg.Connection, person_id: int) -> dict | None:
    """The share of votes missed in the chamber they last voted in, and what is typical there."""
    chamber, listed, absent = conn.execute(
        "select chamber, count(*), count(*) filter (where vote = 'absent') from floor_vote where person_id = %s "
        "group by chamber order by max(held_on) desc limit 1", (person_id,)).fetchone()
    typical = typical_missed(conn).get(chamber)
    if typical is None or listed < MEASURED:
        return None
    return {"share": round(absent / listed, 3), "typical": round(typical, 3)}


def candidate_file(conn: psycopg.Connection, person: dict, race: dict | None, today, race_id: int,
                   races: list[dict] | None = None) -> dict:
    """One file per person, however many races they are in. `race` is the one
    the page leads with; `races` lists them all, newest and biggest first."""
    person_id = person["id"]
    offices = [{"title": title or OFFICE_NAMES.get(office, office), "state": state, "from": None if listed_only else start.year,
                "to": _left(end, today)}
               for office, state, title, start, end, listed_only in conn.execute(
                   "select office, state, title, min(start_date), nullif(max(coalesce(end_date, 'infinity')), 'infinity'), "
                   "bool_and(source = 'open_states') "
                   "from office_term where person_id = %s group by office, state, title order by 4 desc", (person_id,))]
    total, counted, breaks, first, last = conn.execute(
        "select count(*), count(*) filter (where broke_with_party is not null), "
        "count(*) filter (where broke_with_party), min(held_on), max(held_on) "
        "from floor_vote where person_id = %s", (person_id,)).fetchone()
    record = None
    if total:
        record = {"votes": total, "from": first.isoformat(), "to": last.isoformat(),
                  "with_party": round(1 - breaks / counted, 3) if counted else None,
                  "missed": missed(conn, person_id),
                  "explained": vote_rows(conn, person_id, explained=True),
                  "breaks": vote_rows(conn, person_id, only_breaks=True),
                  "recent": vote_rows(conn, person_id, only_breaks=False)}
    return {**{k: person[k] for k in ("id", "name", "party", "party_name", "incumbent", "photo", "website", "raised", "reached", "age")},
            "money": money_detail(conn, race_id, person_id) if race else None,
            # None for someone who holds a seat but is in no race the site covers
            "race": race and {"id": race["id"], "state": race["state"], "special": race["special"],
                              "office": race["office"], "district": race["district"], "cycle": race["cycle"]},
            "races": races or ([race_ref(race, person)] if race else []),
            "next_up": person.get("next_up"),
            "seat": seat(conn, person_id), "sponsored": sponsored(conn, person_id), "desk": desk(conn, person_id),
            "offices": offices, "record": record,
            "committees": [{"name": name, "url": url, "role": role} for name, url, role in conn.execute(
                "select name, url, role from committee_seat where person_id = %s "
                "order by array_position(array['Chair', 'Ranking member', 'Vice chair'], role), name", (person_id,))],
            # what they do or did for a living, and how a field list describes them
            **dict(zip(("work", "role"), conn.execute(
                "select coalesce(occupations, '[]'::jsonb), role_note from person where id = %s", (person_id,)).fetchone())),
            "positions": person["positions"], "stands": stands(conn, person_id)}


@lru_cache(maxsize=1)
def _own_connection() -> psycopg.Connection:
    """One for a worker's whole life: what is the same for everybody (related_votes) is worked out once per connection."""
    from . import db
    return db.connect()


def _write_some(pages: list[tuple]) -> int:
    conn = _own_connection()
    for person, *rest in pages:
        (OUT / "candidate" / f"{person['id']}.json").write_text(
            json.dumps(candidate_file(conn, person, *rest), separators=(",", ":")) + "\n")
    conn.rollback()                               # nothing was changed: do not hold a transaction open
    return len(pages)


def write_people(pages: list[tuple], at_once: int = 50) -> None:
    """Every person's file. They do not depend on each other, so each processor takes some, with its own connection."""
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        for _ in pool.map(_write_some, [pages[i:i + at_once] for i in range(0, len(pages), at_once)]):
            pass                                  # reading the results is what raises an error a worker met


def holders_not_running(conn: psycopg.Connection, index: list[dict], entries: dict, today) -> list[tuple[dict, dict]]:
    """Whoever holds a seat but is in no race: still in office, so still worth a page. With the race for their seat."""
    leaving = {summary["holder"]["id"]: summary for summary in index
               if summary["holder"] and summary["holder"]["id"] not in entries}
    found = []
    for person_id, summary in leaving.items():
        photo, website, born, party = conn.execute(
            "select p.photo_url, p.website, p.birth_date, (select t.party from office_term t where t.person_id = p.id "
            "order by t.start_date desc limit 1) from person p where p.id = %s", (person_id,)).fetchone()
        party = summary["holder"]["party"] or party
        found.append(({"id": person_id, "name": summary["holder"]["name"], "party": party,
                       "party_name": PARTY_NAMES.get(party, party or "Party not listed"), "incumbent": True,
                       "photo": photo, "website": website, "raised": None, "reached": None,
                       "age": born and today.year - born.year - ((today.month, today.day) < (born.month, born.day)),
                       "positions": positions(conn, person_id)}, summary))
    return found


def members_in_no_race(conn: psycopg.Connection, listed: set[int], today) -> list[dict]:
    """Members of Congress whose seat is next up in a year the site does not cover yet."""
    return [{"id": person_id, "name": name, "party": PARTY_CODES.get(party, party), "party_name": PARTY_NAMES.get(PARTY_CODES.get(party, party), party),
             "incumbent": True, "photo": photo, "website": website, "raised": None, "reached": None,
             "age": born and today.year - born.year - ((today.month, today.day) < (born.month, born.day)),
             "positions": positions(conn, person_id), "state": state,
             "next_up": end.year - 1 if end.month == 1 else end.year,          # terms end in the January after an election
             "seat": state.lower() + (f"-{int(district):02d}" if district and int(district) else "-al" if district else "")}
            for person_id, name, party, photo, website, born, state, district, end in conn.execute(
                "select distinct on (p.id) p.id, coalesce(p.display_name, p.full_name), t.party, p.photo_url, p.website, p.birth_date, t.state, t.district, t.end_date "
                "from office_term t join person p on p.id = t.person_id where t.source = 'congress-legislators' "
                "and t.start_date <= %s and t.end_date > %s and not p.id = any(%s) order by p.id, t.start_date desc", (today, today, list(listed)))]


MAP_MIN_POSITIONS = 4
IN_OFFICE, WON, HOLDS_IT = 1, 2, 4      # added together in search.json; the last: the office held is the seat listed


def run(conn: psycopg.Connection, cycle: int = 2026) -> dict:
    """Every race in an office the site draws, whichever election file and
    year brought it in. A person in more than one race gets one page."""
    today = conn.execute("select current_date").fetchone()[0]
    races = conn.execute(
        "select id, state, is_special, name, primary_type, primary_method, general_method, "
        "primary_runoff_date, general_runoff_date, rules_verified, office, district, cycle from race r "
        "where office = any(%s) "
        "and (r.holder_id is not null or exists (select 1 from race_candidate rc where rc.race_id = r.id)) "
        "order by array_position(%s, office), state, district nulls first, is_special, cycle",
        (list(PUBLISHED_OFFICES), list(PUBLISHED_OFFICES))).fetchall()
    for folder in ("race", "candidate"):          # start clean so nobody dropped from the roster lingers
        shutil.rmtree(OUT / folder, ignore_errors=True)
        (OUT / folder).mkdir(parents=True)
    index = []
    state_races: dict[tuple[str, str], list[dict]] = {}       # (state, chamber) -> its districts' races
    people_on_map, race_trial = [], {}
    entries: dict[int, list[tuple]] = {}          # person id -> (person as listed, race file, race id)
    for race in races:
        data = race_file(conn, race, today)
        race_trial[data["id"]] = data["positions_trial"]
        (OUT / "race" / f"{data['id']}.json").write_text(json.dumps(data, indent=1) + "\n")
        for person in data["candidates"]:
            entries.setdefault(person["id"], []).append((person, data, race[0]))
        winners = [{"name": c["name"], "party": c["party"], "party_name": c["party_name"]}
                   for c in data["candidates"] if (c["reached"] or {}).get("outcome") == "won"]
        summary = {"id": data["id"], "state": data["state"], "name": data["name"],
                   "office": data["office"], "district": data["district"], "nonvoting": data["nonvoting"],
                   "special": data["special"], "general": data["dates"]["general"],
                   "cycle": data["cycle"], "holder": data["holder"],
                   "held": data["held"], "has_results": data["results"] is not None,
                   "candidates": len(data["candidates"]),
                   # a district that elects several has winners, never one of them alone
                   "winner": next(iter(winners), None) if data["seats"] == 1 else None,
                   **({"winners": winners} if data["seats"] > 1 else {})}
        if race[10] in STATE_OFFICES:
            state_races.setdefault((data["state"], STATE_OFFICES[race[10]]), []).append(
                {**{k: summary[k] for k in ("id", "special", "general", "held", "candidates", "winner", "winners") if k in summary},
                 "people": {person["id"] for person in data["candidates"]},
                 "district": district_number(data["district"]), "cycle": data["cycle"]})
        else:
            index.append(summary)
    pages: list[tuple] = []                       # one person's page each, written together at the end
    for person_id, listed in entries.items():
        # The race they are still in leads; then the one they raised most for.
        # A seat two years off that they simply hold today comes after any race they have really run.
        listed.sort(key=lambda item: (item[0]["withdrew"], item[0]["status"] == "undecided", -(item[0]["raised"] or 0)))
        person, data, race_id = listed[0]
        lead = {k: data[k] for k in ("id", "state", "special", "office", "district", "cycle")}
        pages.append((person, lead, today, race_id, [race_ref(d, p) for p, d, _ in listed]))
        # The belief map draws everyone with enough positions to be placed.
        if len(person["positions"]) >= MAP_MIN_POSITIONS:
            people_on_map.append({"id": person_id, "name": person["name"], "party_name": person["party_name"],
                                  "state": data["state"], "race": data["id"], "positions": person["positions"],
                                  **({"also": [d["id"] for _, d, _ in listed[1:]]} if len(listed) > 1 else {})})
    leaving = holders_not_running(conn, index, entries, today)
    for person, summary in leaving:
        pages.append((person, None, today, 0))
        if len(person["positions"]) >= MAP_MIN_POSITIONS:
            people_on_map.append({"id": person["id"], "name": person["name"], "party_name": person["party_name"],
                                  "state": summary["state"], "race": summary["id"], "positions": person["positions"]})
    elsewhere = members_in_no_race(conn, {*entries, *(person["id"] for person, _ in leaving)}, today)
    for person in elsewhere:
        pages.append((person, None, today, 0))
        if len(person["positions"]) >= MAP_MIN_POSITIONS:
            people_on_map.append({"id": person["id"], "name": person["name"], "party_name": person["party_name"],
                                  "state": person["state"], "race": None, "positions": person["positions"]})
    (OUT / "people.json").write_text(json.dumps({
        "trial": any(race_trial.values()),
        "people": sorted(people_on_map, key=lambda person: person["id"])}, separators=(",", ":")) + "\n")      # browsers read this one
    explained_votes(conn)
    legislatures = legislature_files(conn, today, entries, state_races, pages)
    write_people(pages)
    # Members whose page comes from their seat are found by that seat: "legislature-mi-lower-77".
    held: dict[int, list[tuple]] = {}             # person id -> the offices they hold today
    for person_id, *term in conn.execute(
            "select person_id, office, state, district from office_term where is_current "
            "or (source = 'congress-legislators' and start_date <= %s and end_date > %s) "
            "or (office = 'governor' and start_date <= %s and coalesce(end_date, 'infinity') > %s)", (today,) * 4):
        held.setdefault(person_id, []).append(tuple(term))
    seated_only = [[person_id, name, f"legislature-{state.lower()}-{'upper' if office == 'state_senate' else 'lower'}-{district}",
                    party or "", IN_OFFICE + HOLDS_IT]
                   for person_id, name, state, office, district, party in conn.execute(
        "select distinct on (p.id) p.id, coalesce(p.display_name, p.full_name), t.state, t.office, t.district, t.party "
        "from office_term t join person p on p.id = t.person_id "
        "where t.is_current and t.source = 'open_states' order by p.id") if person_id not in entries]
    (OUT / "legislatures.json").write_text(json.dumps(legislatures, indent=1) + "\n")
    from . import update                    # here, not at the top: that module publishes with this one
    update.write_site_file(conn)
    (OUT / "races.json").write_text(json.dumps({"cycle": cycle, "races": index}, indent=1) + "\n")
    # For the search page: every person, with the race their page leads with, their
    # party, and whether they hold office now (that seat or another) or won.
    def standing(person_id: int, listed: list[tuple]) -> int:
        won = any((person["reached"] or {}).get("outcome") == "won" for person, _, _ in listed)
        holds_it = bool(listed[0][0]["incumbent"]) or holds_seat(held.get(person_id, []), listed[0][1])
        return IN_OFFICE * (holds_it or person_id in held) + WON * won + HOLDS_IT * holds_it
    (OUT / "search.json").write_text(json.dumps(
        sorted([[person_id, listed[0][0]["name"], listed[0][1]["id"], listed[0][0]["party"] or "", standing(person_id, listed)]
                for person_id, listed in entries.items()] + seated_only
               + [[person["id"], person["name"], summary["id"], person["party"] or "", IN_OFFICE + HOLDS_IT] for person, summary in leaving]
               + [[person["id"], person["name"], person["seat"], person["party"] or "", IN_OFFICE + HOLDS_IT] for person in elsewhere]),
        separators=(",", ":")) + "\n")
    return {"races": len(index), "candidates": sum(r["candidates"] for r in index), "people": len(entries),
            "state_legislative_races": sum(len(listed) for listed in state_races.values()),
            "legislatures": len(legislatures), "members_with_no_race": len(seated_only),
            "members_of_congress_with_no_race": len(elsewhere)}
