"""Stage B, bills: titles, summaries and sponsors from GovInfo.

GovInfo publishes one status file per bill, in one archive per Congress and
bill type. This loads two kinds of bill:

- bills that had a roll call (already in the bill table from the votes stage),
  which get their title, official summary and subject areas; and
- bills a rostered person sponsored or cosponsored, whether or not they were
  ever voted on.

Safe to re-run.
"""

import html
import json
import re
import zipfile
import xml.etree.ElementTree as ET

import psycopg

from . import sources

GOVINFO = "https://www.govinfo.gov/bulkdata/BILLSTATUS"
BILL_TYPES = ("hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres")


def strip_html(text: str | None) -> str | None:
    if not text:
        return None
    text = re.sub(r"</p>\s*<p>|<br\s*/?>|</li>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", text).strip() or None


def parse_bill(xml_bytes: bytes) -> dict | None:
    """Pull what we keep out of one BILLSTATUS file."""
    bill = ET.fromstring(xml_bytes).find("bill")
    if bill is None:
        return None
    # A few files are in an older layout: billType/billNumber, and summaries
    # one level deeper.
    bill_type = bill.findtext("type") or bill.findtext("billType")
    number = bill.findtext("number") or bill.findtext("billNumber")
    if not bill_type or not number:
        return None
    summaries = bill.findall("summaries/summary") + bill.findall("summaries/billSummaries/item")
    latest = max(summaries, key=lambda s: s.findtext("actionDate") or "", default=None)

    def people(path: str) -> list[str]:
        return [item.findtext("bioguideId") for item in bill.findall(path)
                if item.findtext("bioguideId") and not item.findtext("sponsorshipWithdrawnDate")]

    return {
        "number": f"{bill_type.lower()}{number}",
        "session": bill.findtext("congress"),
        "title": bill.findtext("title"),
        "summary": strip_html(latest.findtext("text")) if latest is not None else None,
        "introduced_on": bill.findtext("introducedDate"),
        "source_url": bill.findtext("legislationUrl"),
        "policy_area": bill.findtext("policyArea/name"),
        "subjects": [s.findtext("name") for s in bill.findall("subjects/legislativeSubjects/item")],
        "sponsors": people("sponsors/item"),
        "cosponsors": people("cosponsors/item"),
    }


def load_archive(conn: psycopg.Connection, congress: int, bill_type: str,
                 voted: set[str], people: dict[str, int], refresh: bool) -> dict:
    name = f"BILLSTATUS-{congress}-{bill_type}.zip"
    path = sources.fetch(f"{GOVINFO}/{congress}/{bill_type}/{name}", name, refresh)
    kept = sponsorships = 0
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():
            if not member.endswith(".xml"):
                continue
            bill = parse_bill(archive.read(member))
            if bill is None:
                continue
            ours = [(b, "sponsor") for b in bill["sponsors"] if b in people] + \
                   [(b, "cosponsor") for b in bill["cosponsors"] if b in people]
            if bill["number"] not in voted and not ours:
                continue
            bill_id = conn.execute(
                """
                insert into bill (jurisdiction, session, number, title, summary, introduced_on,
                                  source_url, policy_area, subjects)
                values ('us', %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (jurisdiction, session, number) do update set
                    title = excluded.title, summary = excluded.summary,
                    introduced_on = excluded.introduced_on, source_url = excluded.source_url,
                    policy_area = excluded.policy_area, subjects = excluded.subjects
                returning id
                """,
                (bill["session"], bill["number"], bill["title"], bill["summary"], bill["introduced_on"],
                 bill["source_url"], bill["policy_area"], json.dumps(bill["subjects"])),
            ).fetchone()[0]
            kept += 1
            for bioguide, role in ours:
                conn.execute(
                    "insert into bill_sponsor (bill_id, person_id, role) values (%s, %s, %s) "
                    "on conflict (bill_id, person_id) do update set role = excluded.role",
                    (bill_id, people[bioguide], role))
                sponsorships += 1
    conn.commit()
    return {"bills": kept, "sponsorships": sponsorships}


def run(conn: psycopg.Connection, since_congress: int = 113, refresh: bool = False) -> dict:
    people = dict(conn.execute(
        "select value, person_id from person_external_id where scheme = 'bioguide'").fetchall())
    congresses = sorted({int(row[0]) for row in conn.execute(
        "select distinct session from roll_call where chamber in ('us_senate', 'us_house')")
        if int(row[0]) >= since_congress})

    run_id = conn.execute(
        "insert into pipeline_run (stage) values ('bills') returning id").fetchone()[0]
    totals = {"archives": 0, "bills": 0, "sponsorships": 0}
    for congress in congresses:
        voted = {row[0] for row in conn.execute(
            "select number from bill where jurisdiction = 'us' and session = %s", (str(congress),))}
        for bill_type in BILL_TYPES:
            result = load_archive(conn, congress, bill_type, voted, people, refresh)
            totals["archives"] += 1
            totals["bills"] += result["bills"]
            totals["sponsorships"] += result["sponsorships"]

    row = conn.execute(
        "select count(*) filter (where b.title is not null), count(*) filter (where b.summary is not null), "
        "count(*) from bill b where exists (select 1 from roll_call rc where rc.bill_id = b.id)").fetchone()
    totals.update(voted_bills=row[2], voted_bills_with_title=row[0], voted_bills_with_summary=row[1])
    conn.execute("update pipeline_run set finished_at = now(), summary = %s where id = %s",
                 (json.dumps(totals), run_id))
    conn.commit()
    return totals
