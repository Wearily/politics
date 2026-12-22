"""Keeping things current: what is due, what was lost, and what a person entered by hand."""

import os
from datetime import date, datetime, timedelta, timezone

import pytest

from pipeline import corrections, coverage, elections, enrich, run, sources, statehouse, update, wikipedia

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
SENATE, HOUSE = elections.load("us-senate-2026"), elections.load("us-house-2026")
GENERALS = {SENATE.id: date(2026, 11, 3), HOUSE.id: date(2026, 11, 3)}


def due(last, waits, today=NOW, **how):
    return [(stage, e.id) for stage, e in update.plan([SENATE, HOUSE], GENERALS, waits, last, today, **how)]


def test_every_stage_a_source_names_exists_and_every_download_has_a_source():
    waits = update.how_often(update.register())
    downloads = {stage.name for stage in run.STAGES if stage.downloads}
    assert set(waits) - downloads == update.OUTSIDE
    assert downloads - set(waits) == {"enrich-linked"}         # follows wiki-results


def test_a_source_is_asked_again_only_when_its_time_has_come():
    waits = {"money": {"active": 2, "settled": 30}}
    last = {("money", SENATE.id): NOW - timedelta(days=1), ("money", HOUSE.id): NOW - timedelta(days=3)}
    assert due(last, waits) == [("money", HOUSE.id)]
    assert due(last, waits, today=datetime(2027, 1, 10, tzinfo=timezone.utc)) == []         # settled: monthly
    assert due(last, waits, force=True) == [("money", SENATE.id), ("money", HOUSE.id)]
    assert due({}, waits, only={"polls"}) == []


def test_a_stage_that_serves_every_election_runs_once():
    assert due({}, {"votes": {"active": 2, "settled": 2}}) == [("votes", SENATE.id)]
    calendar = {"calendar": {"active": 14, "settled": 90}}
    assert due({}, calendar) == [("calendar", SENATE.id)]
    assert due({("calendar", HOUSE.id): NOW}, calendar) == []


def test_a_lost_tenth_is_noticed_and_a_small_group_is_not():
    before = {"us_house": {"people": 100, "photo": 50, "age": 10}}
    assert coverage.losses(before, {"us_house": {"people": 95, "photo": 40, "age": 2}}) == ["us_house: photo fell from 50 to 40"]
    assert coverage.losses(before, {}) != []
    assert coverage.changes(before, {"us_house": {"people": 100, "photo": 60, "age": 10}}) == {"us_house photo": "50 -> 60"}


def test_a_correction_says_what_is_wrong_with_it():
    good = {"person": 1, "name": "Pat Doe", "set": {"birth_date": "1970-01-02"}, "source": "https://example.org/a"}
    assert corrections.problems(good) == []
    assert corrections.problems({**good, "source": "a friend"}) == ["source must be an https address"]
    assert corrections.problems({**good, "set": {"withdrew": True}}) == ["withdrew needs a race"]
    assert corrections.problems({**good, "set": {"birth_date": "2020-01-01"}}) == ["birth_date 2020-01-01 is not an adult's"]
    assert "positions cannot be set here" in corrections.problems({**good, "set": {"positions": 1}})[0]
    assert corrections.problems({**good, "set": {"website": None}}) == []
    assert corrections.parse(["withdrew=true", "website="]) == {"withdrew": True, "website": None}


def test_the_corrections_on_file_are_well_formed():
    entries = corrections.load()
    for kind in entries:
        assert [corrections.problems(entry, kind) for entry in entries[kind]] == [[]] * len(entries[kind])


def test_a_page_that_was_joined_is_followed():
    assert corrections.current_number({"merged:5": 9, "merged:9": 12}, 5) == 12


class Response:
    def __init__(self, status, body=b"", headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    __enter__ = lambda self: self
    __exit__ = lambda self, *rest: None
    raise_for_status = lambda self: None

    def iter_content(self, size):
        yield self.body


def test_a_refresh_takes_only_what_is_newer_and_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "CACHE", tmp_path)
    monkeypatch.setattr(sources, "_asked", set())
    asked = []

    def answer(response):
        monkeypatch.setattr(sources.requests, "get", lambda url, **how: asked.append(how["headers"]) or response)

    file = tmp_path / "a.csv"
    file.write_bytes(b"x" * 100)
    answer(Response(304))
    assert sources.fetch("u", "a.csv", refresh=True).read_bytes() == b"x" * 100
    assert "If-Modified-Since" in asked[0]
    sources.fetch("u", "a.csv", refresh=True)
    assert len(asked) == 1                                    # once a run
    sources._asked.clear()
    answer(Response(200, b"x" * 20))
    with pytest.raises(sources.Shrunk):
        sources.fetch("u", "a.csv", refresh=True)
    answer(Response(200, b"y" * 60, {"Content-Length": "90"}))
    with pytest.raises(sources.Shrunk):
        sources.fetch("u", "a.csv", refresh=True)
    assert file.read_bytes() == b"x" * 100
    answer(Response(200, b"y" * 90, {"Last-Modified": "Tue, 01 Dec 2026 00:00:00 GMT"}))
    sources.fetch("u", "a.csv", refresh=True)
    assert file.read_bytes() == b"y" * 90
    assert datetime.fromtimestamp(os.path.getmtime(file), timezone.utc).day == 1


def test_house_campaign_sites_reach_their_own_district():
    page = "\n".join([
        "==District 1==", "First.", "==District 2==", "Second.", "==References==", "== External links ==",
        "'''Official campaign websites for 1st district candidates'''", "*[https://a.example Ann Bee (D)]",
        "'''Official campaign websites for 2nd district candidates'''", "*[https://c.example Cal Dee (R)]"])
    parts = wikipedia.district_sections(page)
    assert "a.example" in parts["01"] and "c.example" not in parts["01"]
    assert wikipedia.campaign_sites(parts["02"])[0][1] == "https://c.example"


def test_articles_already_asked_about_are_not_asked_again(tmp_path, monkeypatch):
    monkeypatch.setattr(wikipedia, "LEAD_IMAGES", tmp_path / "images.json")
    asked = []
    monkeypatch.setattr(wikipedia, "lead_images", lambda batch: asked.extend(batch) or {"A": "a.jpg"})
    day = date(2026, 12, 1)
    assert wikipedia.remembered_images(["A", "B"], day) == {"A": "a.jpg"}
    assert wikipedia.remembered_images(["A", "B"], day + timedelta(days=5)) == {"A": "a.jpg"}
    assert asked == ["A", "B"]
    wikipedia.remembered_images(["A", "B"], day + timedelta(days=40))
    assert asked == ["A", "B", "B"]


def test_saved_pages_are_checked_together_and_only_changed_ones_downloaded(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(wikipedia, "CACHE", tmp_path)
    monkeypatch.setattr(wikipedia, "REVISIONS", tmp_path / "revisions.json")
    monkeypatch.setattr(wikipedia, "LEAD_IMAGES", tmp_path / "lead_images.json")
    monkeypatch.setattr(wikipedia, "_checked", set())
    for name in ("One", "Two"):
        (tmp_path / f"{name.lower()}.json").write_text(json.dumps({"parse": {"title": name, "wikitext": "old"}}))
    (tmp_path / "revisions.json").write_text(json.dumps({"one.json": 5, "two.json": 5}))
    downloaded = []

    def query(titles, prop, **rest):
        if prop == "info":
            return {"One": {"lastrevid": 5}, "Two": {"lastrevid": 6}}
        downloaded.extend(titles)
        return {t: {"revisions": [{"revid": 6, "slots": {"main": {"content": "new"}}}]} for t in titles}

    monkeypatch.setattr(wikipedia, "_query", query)
    assert wikipedia.refresh_saved(pause=0) == {"pages": 2, "unchanged": 1, "downloaded": 1, "refused": False}
    assert downloaded == ["Two"]
    assert wikipedia.fetch("Two", refresh=True) == "new" and wikipedia.fetch("One", refresh=True) == "old"
