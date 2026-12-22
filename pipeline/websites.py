"""Campaign websites, from each campaign committee's registration with the FEC.

The campaign site is the main source for what a candidate says they stand
for, and most challengers have no other listing. The FEC's bulk files leave
the address out, so this asks the FEC's API one committee at a time. Answers
are cached, so the command can be stopped and rerun; without a personal API
key the FEC allows only 40 calls an hour, and the command stops politely when
that runs out and says how many are left.

    python -m pipeline websites
"""

import json
import os
import re

import psycopg
import requests

from . import sources

API = "https://api.open.fec.gov/v1/committee"


class RateLimited(Exception):
    pass


def clean_url(raw: str | None) -> str | None:
    """Committees type these by hand: fix the common slips, drop anything that
    is not a web address."""
    if not raw:
        return None
    url = raw.strip().lower()
    if not url or " " in url or "@" in url or "." not in url:
        return None
    url = re.sub(r"^(https?:/*)?", "", url).rstrip("/")
    if url in ("none", "n/a", "na") or not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}(/\S*)?$", url):
        return None
    return f"https://{url}"


def committee_website(committee_id: str) -> str | None:
    """The registered address for one committee, from the cache or the API."""
    cache = sources.CACHE / "fec_committee" / f"{committee_id}.json"
    if not cache.exists():
        # The key goes in a header so that a saved credential can replace it.
        response = requests.get(f"{API}/{committee_id}/", timeout=60, headers={
            **sources.HEADERS, "X-Api-Key": os.environ.get("FEC_API_KEY", "DEMO_KEY")})
        if response.status_code == 429 or "OVER_RATE_LIMIT" in response.text[:300]:
            raise RateLimited
        response.raise_for_status()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(response.text)
    results = json.loads(cache.read_text()).get("results") or [{}]
    return clean_url(results[0].get("website"))


def run(conn: psycopg.Connection, limit: int | None = None) -> dict:
    # Best-funded first, so a slow run covers the candidates people look up most.
    todo = conn.execute(
        """
        select rc.person_id, rc.committee_id from race_candidate rc
        where rc.is_active and rc.committee_id is not null
        order by rc.receipts desc nulls last limit %s
        """, (limit,)).fetchall()
    found = asked = 0
    stopped = False
    for person_id, committee_id in todo:
        try:
            website = committee_website(committee_id)
        except RateLimited:
            stopped = True
            break
        asked += 1
        if website:
            found += 1
            conn.execute("update person set campaign_website = %s where id = %s", (website, person_id))
    if asked:
        conn.execute("insert into pipeline_run (stage, finished_at) values ('fec-websites', now())")
    conn.commit()
    have, total = conn.execute(
        "select count(*) filter (where p.campaign_website is not null), count(*) "
        "from race_candidate rc join person p on p.id = rc.person_id where rc.is_active").fetchone()
    return {"committees_checked": asked, "websites_found": found, "left_to_check": len(todo) - asked,
            "stopped_by_rate_limit": stopped, "active_candidates_with_campaign_site": have, "of": total}
