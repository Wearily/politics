from datetime import date

from pipeline import polls

TABLE = """
{| class="wikitable"
|- style="vertical-align: bottom"
! Poll source
! Date(s)<br />administered
! Sample<br />size{{efn|name="Key"}}
! Margin<br />{{nowrap|of error}}
! style="width:100px;"| Ken<br />Paxton (R)
! style="width:100px;"| James<br />Talarico (D)
! Other
! Undecided
|-
|style="text-align:left;"|Research Co.<ref>{{cite web |last1=Canseco |title=Texas |url=https://researchco.ca/2026/11/02/midterms/ |website=Research Co.}}</ref>
|October 31 – November 2, 2026
|450 (LV)
|±{{nbsp}}4.6%
|46%
|{{party shading/Democratic}}|'''49%'''
|1%{{efn|name=Brown1|Ted Brown (L) with 1%}}
|4%
|-
| style="text-align: left;"|[[Trafalgar Group]] (R)<ref>{{cite web |url=https://example.org/t.pdf}}</ref>
|October 31 – November 1, 2026
|1,089 (LV)
|±{{nbsp}}2.9%
|'''48%'''
|'''48%'''
|2%
|2%
|-
|style="text-align:left;" rowspan="2"|[[Emerson College]]<ref>{{cite web|url=https://example.org/e}}</ref>{{efn-ua|Poll sponsored by Paxton's campaign}}
|rowspan="2"|October 27–30, 2026
|500 (LV)
|{{sdash}}
|48%
|{{party shading/Democratic}}|'''50%'''
|2%
|{{sdash}}
|-
|600 (RV)
|{{sdash}}
|47%
|49%
|2%
|2%
|}
"""


def test_a_table_of_polls_is_read_row_by_row():
    (_, head, body), = polls.tables(TABLE)
    names, rows = polls.read_table(head, body)
    assert names == ["Ken Paxton (R)", "James Talarico (D)"]
    first, second, third, fourth = rows
    assert (first.pollster, first.start, first.end) == ("Research Co.", date(2026, 10, 31), date(2026, 11, 2))
    assert (first.sample, first.population, first.margin_of_error, first.undecided) == (450, "LV", 4.6, 4)
    assert first.values == {"Ken Paxton (R)": 46, "James Talarico (D)": 49}
    assert first.url == "https://researchco.ca/2026/11/02/midterms/" and first.partisan is None
    assert (second.pollster, second.partisan, second.sample) == ("Trafalgar Group", "R", 1089)
    assert third.sponsor == "Poll sponsored by Paxton's campaign" and third.margin_of_error is None
    # the second row of a pollster that published two samples inherits its name and dates
    assert (fourth.pollster, fourth.population, fourth.end) == ("Emerson College", "RV", date(2026, 10, 30))


def test_dates_in_every_form_the_tables_use():
    assert polls.parse_dates("October 27–30, 2026") == (date(2026, 10, 27), date(2026, 10, 30))
    assert polls.parse_dates("December 29, 2025 – January 3, 2026") == (date(2025, 12, 29), date(2026, 1, 3))
    assert polls.parse_dates("through November 1, 2026") == (date(2026, 11, 1), date(2026, 11, 1))
    assert polls.parse_dates("Late October") is None


def _poll(pollster, end, a, b, partisan=None, sponsor=None, population="LV"):
    return {"pollster": pollster, "end": end, "partisan": partisan, "sponsor": sponsor, "population": population,
            "values": {1: a, 2: b}}


def test_the_average_follows_its_stated_rule():
    day = date(2026, 11, 3)
    rows = [_poll("A", date(2026, 11, 1), 50, 46), _poll("A", date(2026, 10, 20), 40, 40),     # only A's latest counts
            _poll("B", date(2026, 10, 30), 48, 48, partisan="R"),
            _poll("C", date(2026, 10, 29), 60, 30, sponsor="Poll sponsored by Smith's campaign"),   # paid for by a side
            _poll("D", date(2026, 10, 28), 46, 50, sponsor="Sponsored by the Daily News"),
            _poll("E", date(2026, 9, 1), 10, 90)]                                                   # too old
    result = polls.average(rows, day)
    assert result["polls"] == 3 and result["values"] == {1: 48.0, 2: 48.0}
    assert polls.average(rows, day, independent_only=True)["values"] == {1: 48.0, 2: 48.0}
    assert polls.average(rows, day, independent_only=True)["polls"] == 2
    assert polls.average(rows, date(2026, 6, 1)) is None


def test_likely_voters_are_preferred_when_a_pollster_gives_both():
    day = date(2026, 11, 3)
    rows = [_poll("A", date(2026, 11, 1), 47, 49, population="RV"), _poll("A", date(2026, 11, 1), 48, 50, population="LV")]
    assert polls.average(rows, day)["values"] == {1: 48.0, 2: 50.0}
