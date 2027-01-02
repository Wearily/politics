"""State legislatures: who sits in each chamber, what they voted on and what
they sponsored.

Members come from the Open States people file for the state, one row per
sitting member. Bills, sponsors and roll calls come from the Open States API,
which needs a key; the key is added to requests by the environment's network
settings, never by this code. Responses are cached, so only --refresh asks
again.

One person, one page: a member who is also in a race the site covers is the
same person. They are matched by their Wikipedia article where both sides
name one, otherwise by name within the state, and only when exactly one
person fits.

Nothing here reads what a bill means for an issue. State bills have no
official summary to read, so a member's page shows the votes themselves.

Safe to re-run.
"""

import csv
import io
import json
import re
import time
import unicodedata
import zlib
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse

import psycopg
import requests
import yaml

from . import field, roster, sources
from .names import name_tokens
from .votes import broke_with_party

PEOPLE = "https://data.openstates.org/people/current/{state}.csv"
API = "https://v3.openstates.org"
CONFIG = sources.ROOT / "data" / "legislatures.yaml"
PER_PAGE = 20                     # the most the API gives with votes included
PAUSE = 6.5                       # seconds between requests: the free tier allows ten a minute

PARTIES = {"Democratic": "DEM", "Republican": "REP", "Independent": "IND", "Libertarian": "LIB", "Green": "GRE",
           "Democratic-Farmer-Labor": "DFL", "Nonpartisan": "NPA"}
OFFICES = {"upper": "state_senate", "lower": "state_house", "legislature": "state_senate"}
# "other" is how Open States files excused and not-voting members where a journal does not say which
CAST = {"yes": "yea", "no": "nay", "abstain": "present", "other": "absent",
        "absent": "absent", "excused": "absent", "not voting": "absent"}


def known() -> dict:
    return yaml.safe_load(CONFIG.read_text()) or {}


def chamber_key(state: str, classification: str) -> str:
    """'mi:upper'. Congress uses 'us_senate' and 'us_house' in the same column."""
    return f"{state}:{'upper' if classification == 'legislature' else classification}"


def chamber_name(chamber: str, config: dict | None = None) -> str:
    """What a reader calls a chamber: 'Senate', 'House', 'Michigan Senate'."""
    if chamber in ("us_senate", "us_house"):
        return "Senate" if chamber == "us_senate" else "House"
    state, _, side = chamber.partition(":")
    spec = (config if config is not None else known()).get(state, {})
    place = re.sub(r" (Legislature|General Assembly|General Court|Legislative Assembly)$", "", spec.get("name", state.upper()))
    if spec.get(side) == "General Assembly":          # New Jersey's lower house
        return f"{place} General Assembly"
    if side == "upper" and spec.get("upper") == "Legislature":      # Nebraska has one chamber
        return f"{place} Legislature"
    return f"{place} {spec.get(side, 'Senate' if side == 'upper' else 'House')}"


def wikipedia_article(links: str) -> str | None:
    for link in links.split(";"):
        found = re.match(r"https?://en\.wikipedia\.org/wiki/([^#?]+)", link.strip())
        if found:
            return unquote(found.group(1)).replace("_", " ")
    return None


def official_photo(url: str, hosts: list[str]) -> str | None:
    """A portrait only from the legislature or a caucus: the people file also
    links pictures from news sites and other places that are not ours to show."""
    host = urlparse(url.strip()).netloc.lower()
    return url.strip() if host and (host.endswith((".gov", ".us")) or host in hosts) else None


# These sites file portraits by seat, not by person: when a member moves on, the
# same address shows whoever has the seat next, or the chamber's seal.
BY_SEAT = re.compile(r"^https?://(www\.)?(assembly\.state\.ny\.us|nyassembly\.gov|capitol\.tn\.gov|cga\.ct\.gov|"
                     r"legislature\.ky\.gov|nebraskalegislature\.gov|webapi\.assembly\.ca\.gov|house\.louisiana\.gov|"
                     r"senate\.la\.gov)/", re.I)


def shows_seat(url: str, chamber: str, district: str) -> bool:
    """Whether a portrait filed by seat is of the seat this person holds. True for every other address."""
    if not BY_SEAT.match(url):
        return True
    path = urlparse(url).path
    number = int((re.findall(r"\d+", path.rsplit("/", 1)[-1].rsplit(".", 1)[0]) or [0])[-1])
    upper = bool(re.search(r"senate|senpics|nebraska|/s\d", url, re.I))
    if "legislature.ky.gov" in url and upper:                 # senate112.jpg is District 12
        number -= 100
    return upper == (chamber in ("upper", "legislature")) and district.isdigit() and int(district) == number


def drop_old_seat_photos(conn: psycopg.Connection) -> int:
    """Take down portraits of a seat the person does not hold now, whichever run put them there."""
    dropped = 0
    for person_id, url, office, district in conn.execute(
            "select p.id, p.photo_url, t.office, t.district from person p left join office_term t "
            "on t.person_id = p.id and t.is_current and t.office in ('state_house', 'state_senate') "
            "where p.photo_url is not null").fetchall():
        if not shows_seat(url, "upper" if office == "state_senate" else "lower", (district or "").strip()):
            dropped += conn.execute("update person set photo_url = null, photo_license = null where id = %s", (person_id,)).rowcount
    return dropped


def members(state: str, refresh: bool = False) -> list[dict]:
    hosts = known().get(state, {}).get("photo_hosts", [])
    path = sources.fetch(PEOPLE.format(state=state), f"openstates/people-{state}.csv", refresh)
    rows = []
    for row in csv.DictReader(io.StringIO(path.read_text())):
        if row["current_chamber"] not in OFFICES:
            continue
        rows.append({
            "key": row["id"], "name": " ".join(row["name"].split()),
            "first": row["given_name"].strip(), "last": row["family_name"].strip(),
            # where a member runs on several parties' lines, the first is their own
            "party": PARTIES.get(row["current_party"].split("/")[0], "OTH"),
            "district": row["current_district"].strip(), "chamber": row["current_chamber"],
            "born": row["birth_date"] if re.fullmatch(r"\d{4}-\d\d-\d\d", row["birth_date"] or "") else None,
            "photo": official_photo(row["image"], hosts), "any_photo": row["image"].strip() or None,
            "site": row["links"].split(";")[0].strip() or None,
            "article": wikipedia_article(row["sources"] + ";" + row["links"]),
        })
    return rows


def find_member(conn: psycopg.Connection, member: dict, state: str, numbers: dict[str, int]) -> tuple[int, str]:
    """The person's id and how they were found."""
    known_id = conn.execute("select person_id from person_external_id where scheme = 'open_states' and value = %s",
                            (member["key"],)).fetchone()
    if known_id:
        return known_id[0], "seen before"
    person_id, how = None, "new"
    if member["article"]:
        row = conn.execute("select person_id from person_external_id where scheme = 'wikipedia' and value = %s",
                           (member["article"],)).fetchone()
        if row:
            person_id, how = row[0], "same Wikipedia article"
    if person_id is None:
        # Someone in one of this state's races under the same name and party, who is not
        # sitting in Congress: a member of Congress cannot also hold a state seat, and two
        # people in one state do share names (Robert Garcia, Mike Johnson).
        same = {row[0] for row in conn.execute(
            """
            select distinct p.id, p.first_name, p.last_name from person p
            join race_candidate rc on rc.person_id = p.id join race r on r.id = rc.race_id
            where r.state = %s and p.last_name ilike %s
              and (case when rc.party_code = 'DFL' then 'DEM' else rc.party_code end) = %s
              and not exists (select 1 from office_term t where t.person_id = p.id
                              and t.office in ('us_senate', 'us_house') and coalesce(t.end_date, 'infinity') > current_date)
              and not exists (select 1 from person_external_id x where x.person_id = p.id and x.scheme = 'open_states')
            """, (state.upper(), member["last"], "DEM" if member["party"] == "DFL" else member["party"]))
            if field.same_person(member["name"], row[1] or "", row[2])
            and name_tokens(member["first"]) & name_tokens(row[1] or "")}
        if len(same) == 1:
            person_id, how = same.pop(), "same name and party in a race in this state"
    if person_id is None:
        return field.find_person(conn, field.Listed(member["key"], member["name"], "declared", member["party"], None, ""),
                                 {}, 0, numbers, scheme="open_states", by_name=False)
    conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, 'open_states', %s) "
                 "on conflict (scheme, value) do nothing", (person_id, member["key"]))
    return person_id, how


def load_members(conn: psycopg.Connection, state: str, session: str | None, refresh: bool = False) -> dict:
    """Everyone sitting now. Returns Open States id -> (person id, party, chamber)."""
    numbers = roster.load_numbers()
    today = date.today()
    start = date(int(session[:4]) if session and re.match(r"(19|20)\d\d", session) else today.year - (today.year + 1) % 2, 1, 1)
    seated, matched = {}, []
    sitting = members(state, refresh)
    for member in sitting:
        person_id, how = find_member(conn, member, state, numbers)
        if how not in ("new", "seen before"):
            matched.append(f"{member['name']}: {how}")
        if member["any_photo"] and not member["photo"]:      # taken on an earlier run, before the host was ruled out
            conn.execute("update person set photo_url = null where id = %s and photo_url = %s", (person_id, member["any_photo"]))
        conn.execute(
            "update person set display_name = coalesce(display_name, %s), photo_url = coalesce(photo_url, %s), "
            "birth_date = coalesce(birth_date, %s), website = coalesce(website, %s) where id = %s",
            (member["name"], member["photo"], member["born"], member["site"], person_id))
        if member["article"]:
            conn.execute("insert into person_external_id (person_id, scheme, value) values (%s, 'wikipedia', %s) "
                         "on conflict (scheme, value) do nothing", (person_id, member["article"]))
        office = OFFICES[member["chamber"]]
        # The people file says who sits now, not since when, so the term is dated from the session.
        held = conn.execute(
            "update office_term set district = %s, party = %s, state = %s, end_date = null where person_id = %s "
            "and office = %s and source = 'open_states' and is_current",
            (member["district"], member["party"], state.upper(), person_id, office)).rowcount
        if not held:
            conn.execute(
                "insert into office_term (person_id, office, state, district, party, start_date, source, is_current) "
                "values (%s, %s, %s, %s, %s, %s, 'open_states', true) on conflict (person_id, office, start_date) "
                "do update set district = excluded.district, party = excluded.party, state = excluded.state, "
                "is_current = true, end_date = null, source = 'open_states'",
                (person_id, office, state.upper(), member["district"], member["party"], start))
        seated[member["key"]] = (person_id, member["party"], member["chamber"])
    # Whoever the file no longer lists has left the seat.
    conn.execute(
        "update office_term set is_current = false, end_date = coalesce(end_date, current_date) "
        "where source = 'open_states' and state = %s and is_current and not person_id = any(%s)",
        (state.upper(), [person_id for person_id, _, _ in seated.values()]))
    drop_old_seat_photos(conn)
    roster.save_numbers(conn, numbers)
    return {"seated": seated, "matched": matched, "sitting": sitting}


def _folder(state: str, session: str) -> Path:
    return sources.CACHE / "openstates" / state / session


def held_bills(state: str, session: str) -> dict[str, dict]:
    """Every bill already downloaded, newest copy of each."""
    bills: dict[str, dict] = {}
    for path in sorted(_folder(state, session).glob("*.json")):
        for bill in json.loads(path.read_text())["results"]:
            if bill["id"] not in bills or bill["updated_at"] >= bills[bill["id"]]["updated_at"]:
                bills[bill["id"]] = bill
    return bills


def ask_api(path: str, params) -> dict:
    """One request. A first refusal is waited out, since it may only be the
    limit per minute; a second means the day's allowance is gone."""
    for attempt in range(4):
        response = requests.get(f"{API}/{path}", params=params, timeout=120, headers=sources.HEADERS)
        if response.status_code not in (429, 500, 502, 503, 504) or (response.status_code == 429 and attempt):
            break
        time.sleep(20 * (attempt + 1))
    if response.status_code == 429:
        raise OutOfRequests()
    response.raise_for_status()
    time.sleep(PAUSE)
    return response.json()


def api_page(state: str, session: str, page: int, since: str | None) -> dict:
    """One page of the session's bills in the order they were last changed.
    That order has no ties, so walking the pages misses nothing; sorting by
    date of introduction does, because hundreds of bills share a date."""
    params = [("jurisdiction", state), ("session", session), ("sort", "updated_asc"),
              ("per_page", PER_PAGE), ("page", page),
              ("include", "votes"), ("include", "sponsorships"), ("include", "sources"),
              ("include", "abstracts")]
    if since:
        params.append(("updated_since", since))
    return ask_api("bills", params)


SETTLED_DAYS = 120               # by then a session has held most of its floor votes
OLDEST_YEARS = 3                 # every legislature meets at least every other year, so an older "newest" session is a mistake


def newest_regular(sessions: list[dict], today: str) -> str | None:
    """The newest regular session far enough along to say something. One that
    opened last month has hardly a vote in it, so the one before is read
    instead. Some states' sessions come without a kind, and then only the name
    tells a special one apart."""
    def opened(item: dict) -> str:      # some are listed without a date, and only the name says the year
        year = re.search(r"\b20\d\d\b", item.get("name") or "")
        return item.get("start_date") or (f"{year[0]}-01-01" if year else "9")
    sessions = [{**item, "start_date": opened(item)} for item in sessions]
    settled = (date.fromisoformat(today) - timedelta(days=SETTLED_DAYS)).isoformat()
    begun = [item for item in sessions if item["start_date"] <= today and (
        item.get("classification") in ("primary", "regular")
        or not item.get("classification") and "special" not in (item.get("name") or "").lower())]
    begun = [item for item in begun if item["start_date"] <= settled] or begun
    newest = max(begun, key=lambda item: item["start_date"], default=None)
    return newest["identifier"] if newest and int(newest["start_date"][:4]) > int(today[:4]) - OLDEST_YEARS else None


def session_of(state: str, spec: dict, ask: bool = False) -> str | None:
    """The session to read: the one named in the settings file, else the
    state's newest regular session that is well under way, asked of Open States once
    and remembered."""
    if spec.get("session"):
        return spec["session"]
    note = sources.CACHE / "openstates" / state / "session.txt"
    if note.exists():
        return note.read_text().strip() or None
    if not ask:
        return None
    answer = ask_api(f"jurisdictions/{state}", {"include": "legislative_sessions"})
    listed = answer.get("legislative_sessions", [])
    note.parent.mkdir(parents=True, exist_ok=True)
    (note.parent / "sessions.json").write_text(json.dumps(listed, indent=1))
    newest = newest_regular(listed, date.today().isoformat())
    if newest is None:
        LAST_DOWNLOAD["no_session"] = f"no recent regular session listed; see {note.parent / 'sessions.json'}"
        return None
    note.write_text(newest + "\n")
    return newest


class OutOfRequests(Exception):
    """The key's allowance for the day is used up. What has arrived is kept,
    and the next run carries on from there."""


def download(state: str, session: str) -> dict:
    """Fetch what is not held yet: everything the first time, afterwards only
    bills changed since the newest one held. Each page is saved as it
    arrives, so a run that stops picks up where it left off."""
    folder = _folder(state, session)
    folder.mkdir(parents=True, exist_ok=True)
    walked = [bill["updated_at"] for path in folder.glob("changed-*.json")
              for bill in json.loads(path.read_text())["results"]]
    since = max(walked)[:19] if walked else None
    stamp = time.strftime("%Y%m%d%H%M%S")
    page, pages, total = 1, 0, None
    while True:
        try:
            data = api_page(state, session, page, since)
        except OutOfRequests:
            return {"pages_fetched": pages, "stopped": "the day's allowance of requests ran out; run again tomorrow"}
        (folder / f"changed-{stamp}-{page:04d}.json").write_text(json.dumps(data))
        pages += 1
        total = data["pagination"]["total_items"]
        if page >= data["pagination"]["max_page"]:
            (folder / "walked.txt").write_text(stamp + "\n")      # the whole session has been walked at least once
            return {"pages_fetched": pages, "bills_changed": total}
        page += 1


def complete(state: str, session: str) -> bool:
    """Whether every bill of the session has been downloaded at least once."""
    return (_folder(state, session) / "walked.txt").exists()


LAST_DOWNLOAD: dict = {}

# Which state's votes to fetch next. First the states whose governor is in the
# 2028 presidential field, then those electing a governor in 2028, then the
# rest by size. A state already held whole is skipped.
ORDER = ("ga ky ca fl in nh ut wa wv mo nd de vt mt "
         "tx ny il oh nj va tn ma md mn co al sc la or ok ct ia ar ms ks nm ne id hi me ri sd ak wy").split()


def run_next(conn: psycopg.Connection) -> dict:
    """Work through ORDER until the day's allowance of requests is used up."""
    done = {}
    for state in ORDER:
        session = session_of(state, known().get(state, {}))
        if session and complete(state, session):
            continue
        LAST_DOWNLOAD.clear()
        done[state] = run(conn, state, refresh=True)
        if "stopped" in LAST_DOWNLOAD:
            break
    return {"states": done, "still_to_fetch": [state for state in ORDER if not (
        (session := session_of(state, known().get(state, {}))) and complete(state, session))]}


def session_bills(state: str, session: str, refresh: bool = False):
    """Every bill of the session. Downloads when nothing is held or on a refresh."""
    if refresh or not complete(state, session):
        LAST_DOWNLOAD.update(download(state, session))
    # a request for a draft (Montana's "LC 1984") is not a bill; the ones that became bills are listed again as bills
    yield from (bill for bill in held_bills(state, session).values() if not bill["identifier"].startswith("LC "))


def summary_of(bill: dict) -> str | None:
    """The legislature's own summary, where it writes one, without the bill
    number in front and the name of the staff member who signed it."""
    text = "\n".join((item.get("abstract") or "").strip() for item in bill.get("abstracts") or []).strip()
    text = re.sub(r"^[A-Z]{2,4} \d+ - ", "", re.sub(r"\n\s*[A-Z][A-Z .'-]+$", "", text)).strip()
    # Some states put the title there, or a line that says nothing more.
    def plain(words: str) -> str:
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", words.lower()).split())
    return text if len(text) > 60 and plain(text) not in plain(bill.get("title") or "") else None


# Clerks' shorthand, spelled out.
SHORTHAND = {"itl": "Inexpedient to legislate (kill the bill)", "inexpedient to legislate": "Inexpedient to legislate (kill the bill)",
             "otp": "Ought to pass", "otpa": "Ought to pass with amendment", "veto message -": "Override the veto",
             "adopt cofc report": "Adopt the conference report"}


def question_of(vote: dict) -> str:
    """The motion without the clerk's tally: 'passed; given immediate effect'."""
    text = re.split(r"(?i)(?<=\w)(?: on a)?\s+Roll Call\b|\s+-\s+AYES:|\s+--\s+Needed\b", vote["motion_text"] or "", flags=re.I)[0].strip(" ;,")
    text = SHORTHAND.get(text.lower(), text)
    # Montana: "Do Pass" is the whole chamber voting, "do_pass" is a committee.
    if re.fullmatch(r"Do (Not )?(Pass|Concur|Adopt)( As Amended)?", text):
        return f"Floor vote: {text.lower()}"
    if re.fullmatch(r"[a-z]+(_[a-z]+)+", text):
        return f"Committee vote: {text.replace('_', ' ')}"
    return text[:1].upper() + text[1:] if text else "(not recorded)"


# Open States files nearly every motion as a vote on passage, so the clerk's
# own words are read first. In this order: the first that fits decides.
MOTIONS = [(re.compile(pattern), kind) for pattern, kind in (
    (r"^floor vote: do not pass", "against"),
    (r"^floor vote: do (pass|concur|adopt)", "passage"),
    (r"^amd-", "amendment"),
    # Vermont often records only that a question was agreed to, not which one
    (r"^which was (dis)?agreed to|^roll call, requested by", "other"),
    (r"^third read and passed with amendments|conference committee report", "passage"),
    (r"^[hs]?[cs]?s#?\d* adopted", "amendment"),
    (r"^motion\b.*(reconsider|table|co-introduce|to read)", "other"),
    (r"previous question|\bnot concur", "other"),
    (r"final passage", "passage"),
    # agreeing to the other chamber's changes is the last vote a bill needs
    (r"concurrence in|^unfinished business.*concurrence|amendments? and passed bill$", "passage"),
    (r"^(inexpedient|indefinitely postpone|postpone indefinitely)", "against"),
    (r"^ought to pass( w/ ?amendment| with amendment)?$", "passage"),
    # when a bill starts, whether to take it up, and what to do with it for now
    (r"^effect(ive)?\b|^suspend|rule suspended|^special order|^(refer to )?interim study|^retained|^misc$|^emergency clause", "other"),
    (r"^(laid on |remove from |motion to )?table\b|^committee( report -.*)?$|\bsubstitute(d| adoption failed)$", "other"),
    (r"^(?!.*pass).*\breconsider", "other"),
    # a floor amendment, named by its number or by who offered it
    (r"^[hs]fa\b|^aa? - \d+|^a\d+ |^[hs]\w+ \d+ - .* - 2nd reading$", "amendment"),
    (r"^[hs]\w+ \d+ - (?!.*reading)", "other"),
    (r"amendment", "amendment"),
)]


def vote_type(vote: dict) -> str:
    """What was voted on. "against" is a vote to kill the bill, where a yes is a no."""
    kinds, words = vote.get("motion_classification") or [], question_of(vote).lower()
    for pattern, kind in MOTIONS:
        if pattern.search(words):
            return kind
    if "amendment" in kinds:
        return "amendment"
    return "passage" if "passage" in kinds or "veto-override" in kinds else "other"


def roll_number(vote_id: str) -> int:
    """A steady whole number for a roll call, from its Open States id."""
    return zlib.crc32(vote_id.encode()) & 0x7FFFFFFF


def plain_words(name: str) -> list[str]:
    letters = unicodedata.normalize("NFKD", name.replace("-", " ")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", letters).split()


def by_name(printed: str, chamber: str, sitting: list[dict]) -> str | None:
    """The member a vote names, where Open States did not say who it is: a last
    name alone has to be the only one in that chamber, a full name the only one
    in the legislature (members do change chamber). Otherwise nobody."""
    words = plain_words(printed.partition(",")[0])
    if "," in printed:
        first = set(plain_words(printed.partition(",")[2]))
    else:
        first, words = set(words[:-1]), words if len(words) == 1 else words[-1:]
    found = {member["key"] for member in sitting
             if (last := plain_words(member["last"])) and (last[-1] in words if first else last[-1:] == words)
             and (first & set(plain_words(f"{member['first']} {member['name']}")) - set(last) if first else member["chamber"] == chamber)}
    return found.pop() if len(found) == 1 else None


def load_bill(conn: psycopg.Connection, state: str, session: str, bill: dict, seated: dict, sitting: list[dict] = []) -> dict:
    source = next((item["url"] for item in bill.get("sources") or [] if item.get("url")), None) or bill.get("openstates_url")
    bill_id = conn.execute(
        "insert into bill (jurisdiction, session, number, title, introduced_on, source_url, subjects, summary) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict (jurisdiction, session, number) do update set "
        "title = excluded.title, introduced_on = excluded.introduced_on, source_url = excluded.source_url, "
        "subjects = excluded.subjects, summary = coalesce(excluded.summary, bill.summary) returning id",
        (state, session, bill["identifier"], bill["title"], (bill.get("first_action_date") or "")[:10] or None,
         source, json.dumps(bill.get("subject") or []), summary_of(bill))).fetchone()[0]
    sponsors = 0
    for sponsor in bill.get("sponsorships") or []:
        person = seated.get((sponsor.get("person") or {}).get("id"))
        if person:
            sponsors += 1
            conn.execute(
                "insert into bill_sponsor (bill_id, person_id, role) values (%s, %s, %s) "
                "on conflict (bill_id, person_id) do update set role = excluded.role",
                (bill_id, person[0], "sponsor" if sponsor.get("primary") else "cosponsor"))
    roll_calls = cast = unmatched = 0
    for vote in bill.get("votes") or []:
        if not vote.get("start_date"):
            continue
        chamber = chamber_key(state, vote["organization"]["classification"])
        split = defaultdict(lambda: {"yea": 0, "nay": 0})
        rows = []
        named = {(line.get("voter") or {}).get("id") for line in vote["votes"]}
        for line in vote["votes"]:
            how = CAST.get(line["option"], "absent")
            voter = line.get("voter") or {}
            who = voter.get("id") or by_name(line["voter_name"], vote["organization"]["classification"], sitting)
            person = seated.get(who) if voter or who not in named else None      # nobody votes twice
            party = person[1] if person else PARTIES.get(voter.get("party"))
            if how in ("yea", "nay") and party:
                split[party][how] += 1
            if person:
                rows.append((person[0], how, party))
            else:
                unmatched += 1
        counts = {item["option"]: item["value"] for item in vote.get("counts") or []}
        roll_id = conn.execute(
            """
            insert into roll_call (chamber, session, number, held_on, bill_id, question, vote_type, yeas, nays,
                                   party_split, result, source_url, source_id)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (source_id) where source_id is not null do update set
                held_on = excluded.held_on, bill_id = excluded.bill_id, question = excluded.question,
                vote_type = excluded.vote_type, yeas = excluded.yeas, nays = excluded.nays,
                party_split = excluded.party_split, result = excluded.result, source_url = excluded.source_url
            returning id
            """,
            (chamber, session, roll_number(vote["id"]), vote["start_date"][:10], bill_id, question_of(vote),
             vote_type(vote), counts.get("yes", 0), counts.get("no", 0), json.dumps(split),
             {"pass": "Passed", "fail": "Failed"}.get(vote.get("result"), vote.get("result")),
             next((item["url"] for item in vote.get("sources") or [] if item.get("url")), None),
             vote["id"])).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                "insert into vote_cast (roll_call_id, person_id, vote, broke_with_party) values (%s, %s, %s, %s) "
                "on conflict (roll_call_id, person_id) do update set vote = excluded.vote, "
                "broke_with_party = excluded.broke_with_party",
                [(roll_id, person_id, how, broke_with_party(how, split.get(party))) for person_id, how, party in rows])
        roll_calls += 1
        cast += len(rows)
    return {"sponsors": sponsors, "roll_calls": roll_calls, "votes": cast, "unmatched": unmatched}


def run(conn: psycopg.Connection, state: str, refresh: bool = False, members_only: bool = False) -> dict:
    state = state.lower()
    spec = known().get(state)
    if not spec:
        raise SystemExit(f"{state} is not in data/legislatures.yaml")
    run_id = conn.execute("insert into pipeline_run (stage, election) values ('statehouse', %s) returning id",
                          (f"legislature-{state}",)).fetchone()[0]
    try:
        session = session_of(state, spec, ask=not members_only)
    except OutOfRequests:
        session = None
        LAST_DOWNLOAD["stopped"] = "the day's allowance of requests ran out; run again tomorrow"
    loaded = load_members(conn, state, session, refresh)
    conn.commit()
    report = {"state": state, "session": session, "members": len(loaded["seated"]),
              "already_on_file": loaded["matched"], "bills": 0, "roll_calls": 0, "votes": 0,
              "sponsorships": 0, "votes_by_people_not_seated_now": 0}
    if not members_only and session:
        for bill in session_bills(state, session, refresh):
            result = load_bill(conn, state, session, bill, loaded["seated"], loaded["sitting"])
            report["bills"] += 1
            report["roll_calls"] += result["roll_calls"]
            report["votes"] += result["votes"]
            report["sponsorships"] += result["sponsors"]
            report["votes_by_people_not_seated_now"] += result["unmatched"]
            if report["bills"] % 200 == 0:
                conn.commit()
    report["download"] = dict(LAST_DOWNLOAD)
    report["whole_session_held"] = bool(session) and complete(state, session)
    conn.execute("update pipeline_run set finished_at = now(), summary = %s where id = %s",
                 (json.dumps(report), run_id))
    if not members_only and session:
        conn.execute("insert into pipeline_run (stage, election, finished_at) values ('statehouse-votes', %s, now())",
                     (f"legislature-{state}",))
    conn.commit()
    return report
