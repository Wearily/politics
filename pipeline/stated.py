"""Stated positions from quotes.

The full stage (fetch each campaign site, split it into passages, have a
model find the passages that take a position) is not built. This loads
quotes that were already read and placed on axes, checks every quote really
is on the saved page, and turns them into stated evidence and stated
positions. The quotes live in data/judgments/stated/: see pipeline/judgments.py.
"""

import hashlib
import json
import re
from collections import defaultdict
from datetime import date

import psycopg

from engine.aggregate import Evidence, aggregate

from .label_bills import ANCHOR_VALUES, CONFIDENCE

EXTRACTOR_VERSION = "pilot stated in-session"
REPORTED_WEIGHT = 0.75       # a sentence about the candidate counts for less than their own words


def squash(text: str) -> str:
    """Lower-case with all runs of white space made one space, so a quote can
    be found on a page whatever its line breaks."""
    return re.sub(r"\s+", " ", text).strip().lower()


def missing_quotes(items: list[dict], pages: dict[str, str]) -> list[dict]:
    """Items whose quote is not word for word on the page it cites."""
    return [item for item in items
            if squash(item["quote"]) not in squash(pages.get(item["url"], ""))]


CONFIDENCE_ORDER = ["low", "medium", "high"]


def agreeing(first: list[dict], second: list[dict]) -> list[dict]:
    """Two independent readings of the same pages -> the items to keep.

    An item is kept when both readers placed the same person on the same
    scale no more than one step apart. Where they differ by a step the more
    moderate position is used, and the lower of the two confidences always.
    Quotes come from the first reader."""
    other: dict[tuple[int, str], list[dict]] = defaultdict(list)
    for item in second:
        other[(item["person_id"], item["axis_id"])].append(item)
    kept = []
    for item in first:
        matches = [m for m in other.get((item["person_id"], item["axis_id"]), [])
                   if abs(m["position"] - item["position"]) <= 1]
        if not matches:
            continue
        match = min(matches, key=lambda m: abs(m["position"] - item["position"]))
        position = min(item["position"], match["position"], key=lambda value: abs(value - 3))
        confidence = min(item["confidence"], match["confidence"], key=CONFIDENCE_ORDER.index)
        kept.append({**item, "position": position, "confidence": confidence})
    return kept


def load(conn: psycopg.Connection, items: list[dict], pages: dict[str, str],
         today: date | None = None) -> dict:
    """Items are {person_id, url, axis_id, position, confidence, quote,
    fetched_on, reported?, said_on?}. Replaces every stated position of the people named."""
    today = today or date.today()
    bad = missing_quotes(items, pages)
    if bad:
        raise ValueError(f"{len(bad)} quotes are not on their page: {[b['quote'][:40] for b in bad]}")
    axis_version = conn.execute("select max(version) from axis").fetchone()[0]
    people = sorted({item["person_id"] for item in items})
    conn.execute("delete from evidence where kind = 'stated' and person_id = any(%s)", (people,))
    conn.execute("delete from position where kind = 'stated' and person_id = any(%s)", (people,))

    documents: dict[tuple[int, str], int] = {}
    grouped = defaultdict(list)
    for item in items:
        key = (item["person_id"], item["url"])
        if key not in documents:
            body = pages[item["url"]]
            digest = hashlib.sha256(body.encode()).hexdigest()
            row = conn.execute(
                "insert into source_document (person_id, kind, url, content_hash, body) "
                "values (%s, %s, %s, %s, %s) "
                "on conflict (url, content_hash) do update set fetched_at = now() returning id",
                (key[0], "other" if item.get("reported") else "floor_statement" if item.get("said_on") else "campaign_site", key[1], digest, body)).fetchone()
            documents[key] = row[0]
        document_id = documents[key]
        position = conn.execute(
            "select coalesce(max(position), -1) + 1 from passage where document_id = %s",
            (document_id,)).fetchone()[0]
        passage_id = conn.execute(
            "insert into passage (document_id, position, body) values (%s, %s, %s) returning id",
            (document_id, position, item["quote"])).fetchone()[0]
        fetched = date.fromisoformat(item.get("said_on") or item["fetched_on"])
        value = ANCHOR_VALUES[item["position"] - 1]
        confidence = CONFIDENCE[item["confidence"]]
        weight = REPORTED_WEIGHT if item.get("reported") else 1.0
        conn.execute(
            "insert into evidence (person_id, axis_id, axis_version, kind, source_type, passage_id, "
            "value, quote, confidence, specificity, dated, extractor_version) "
            "values (%s, %s, %s, 'stated', 'passage', %s, %s, %s, %s, %s, %s, %s)",
            (item["person_id"], item["axis_id"], axis_version, passage_id, value, item["quote"],
             confidence, weight, fetched, EXTRACTOR_VERSION))
        grouped[(item["person_id"], item["axis_id"])].append(
            Evidence(value, confidence, fetched, specificity=weight))

    positions = 0
    for (person_id, axis_id), evidence in grouped.items():
        result = aggregate(evidence, "stated", today)
        if result is None:
            continue
        positions += 1
        conn.execute(
            "insert into position (person_id, axis_id, axis_version, kind, value, confidence, spread, "
            "evidence_count, is_mixed, shifted_from) values (%s, %s, %s, 'stated', %s, %s, %s, %s, %s, %s)",
            (person_id, axis_id, axis_version, result.value, result.confidence, result.spread,
             result.evidence_count, result.is_mixed, result.shifted_from))
    conn.commit()
    return {"quotes": len(items), "people": len(people), "positions": positions}
