from pipeline.bills import parse_bill, strip_html
from pipeline.election_calendar import rule_mismatches
from pipeline.enrich import summarise

WD = "http://www.wikidata.org/entity/"


def test_summarise_ties_rows_to_people_by_fec_id_or_known_wikidata_id():
    rows = [
        {"item": WD + "Q1", "itemLabel": "Ann Example", "fec": "S1", "image": "http://img/a.jpg", "bioguide": "E000001"},
        {"item": WD + "Q1", "itemLabel": "Ann Example", "fec": "S1", "website": "https://ann.example"},
        {"item": WD + "Q2", "itemLabel": "Q2"},                      # known item, no English label
        {"item": WD + "Q9", "itemLabel": "Stranger", "fec": "S999"},  # not on our roster
    ]
    records, conflicts = summarise(rows, {"S1": 10}, {"Q2": 20})
    assert records == {
        10: {"wikidata": "Q1", "display_name": "Ann Example", "photo_url": "https://img/a.jpg",
             "bioguide": "E000001", "website": "https://ann.example"},
        20: {"wikidata": "Q2"},
    }
    assert conflicts == {}


def test_one_person_pointing_at_two_wikidata_items_is_a_conflict_not_a_record():
    rows = [{"item": WD + "Q1", "itemLabel": "A", "fec": "S1"}, {"item": WD + "Q2", "itemLabel": "B", "fec": "H1"}]
    records, conflicts = summarise(rows, {"S1": 10, "H1": 10})
    assert records == {} and conflicts == {10: {"Q1", "Q2"}}


def test_rule_mismatches():
    plain = {"primary_method": "plurality", "general_method": "plurality"}
    runoff = {"primary_method": "majority_runoff", "general_method": "majority_runoff"}
    assert rule_mismatches(plain, {"P", "G"}) == []
    assert rule_mismatches(runoff, {"P", "R", "G", "GR"}) == []
    assert rule_mismatches(plain, {"P", "G", "GR"}) == ["calendar lists a general runoff"]
    assert rule_mismatches(runoff, {"P", "G", "GR"}) == ["rules expect a primary runoff the calendar does not list"]
    assert rule_mismatches(plain, {"G"}) == ["calendar has no primary date"]


def test_strip_html():
    assert strip_html("<p>One&nbsp;<em>two</em> &amp; three.</p> <p>Four.</p>") == "One two & three.\nFour."
    assert strip_html("") is None and strip_html(None) is None


def test_parse_bill_takes_latest_summary_and_skips_withdrawn_cosponsors():
    xml = b"""<billStatus><bill>
      <number>36</number><type>SJRES</type><congress>119</congress>
      <introducedDate>2025-03-11</introducedDate>
      <legislationUrl>https://www.congress.gov/bill/119th-congress/senate-joint-resolution/36</legislationUrl>
      <sponsors><item><bioguideId>A000001</bioguideId></item></sponsors>
      <cosponsors>
        <item><bioguideId>B000002</bioguideId></item>
        <item><bioguideId>C000003</bioguideId><sponsorshipWithdrawnDate>2025-04-01</sponsorshipWithdrawnDate></item>
      </cosponsors>
      <policyArea><name>Finance and Financial Sector</name></policyArea>
      <subjects><legislativeSubjects><item><name>Consumer credit</name></item></legislativeSubjects></subjects>
      <summaries>
        <summary><actionDate>2025-03-11</actionDate><text><![CDATA[<p>Old.</p>]]></text></summary>
        <summary><actionDate>2025-06-01</actionDate><text><![CDATA[<p>New.</p>]]></text></summary>
      </summaries>
      <title>A joint resolution.</title>
    </bill></billStatus>"""
    assert parse_bill(xml) == {
        "number": "sjres36", "session": "119", "title": "A joint resolution.", "summary": "New.",
        "introduced_on": "2025-03-11",
        "source_url": "https://www.congress.gov/bill/119th-congress/senate-joint-resolution/36",
        "policy_area": "Finance and Financial Sector", "subjects": ["Consumer credit"],
        "sponsors": ["A000001"], "cosponsors": ["B000002"], "amendments": [],
    }
    assert parse_bill(b"<billStatus/>") is None


def test_parse_bill_reads_the_older_file_layout():
    xml = b"""<billStatus><bill>
      <billNumber>4200</billNumber><billType>HR</billType><congress>113</congress>
      <title>An older bill.</title>
      <summaries><billSummaries><item><actionDate>2014-03-11</actionDate>
        <text><![CDATA[<p>Old layout.</p>]]></text></item></billSummaries></summaries>
    </bill></billStatus>"""
    bill = parse_bill(xml)
    assert (bill["number"], bill["session"], bill["summary"]) == ("hr4200", "113", "Old layout.")


def test_louisiana_december_date_is_not_a_senate_runoff():
    from pipeline import election_calendar
    assert "GR" in election_calendar.corrections(2026)["LA"]


def test_parse_bill_keeps_amendments_that_got_a_recorded_vote():
    from pipeline.bills import parse_bill
    xml = b"""<billStatus><bill><type>HR</type><number>8800</number><congress>119</congress>
      <amendments>
        <amendment><number>266</number><type>HAMDT</type>
          <purpose>Amendment sought to require a report.</purpose>
          <sponsors><item><bioguideId>G000576</bioguideId><fullName>Rep. Grothman, Glenn [R-WI-6]</fullName></item></sponsors>
          <actions><actions>
            <item><recordedVotes><recordedVote><rollNumber>276</rollNumber><chamber>House</chamber><sessionNumber>2</sessionNumber></recordedVote></recordedVotes></item>
            <item><recordedVotes><recordedVote><rollNumber>276</rollNumber><chamber>House</chamber><sessionNumber>2</sessionNumber></recordedVote></recordedVotes></item>
          </actions></actions>
        </amendment>
        <amendment><number>267</number><type>HAMDT</type><purpose>Agreed to by voice.</purpose></amendment>
      </amendments></bill></billStatus>"""
    assert parse_bill(xml)["amendments"] == [{
        "kind": "HAMDT", "number": "266", "purpose": "Amendment sought to require a report.",
        "sponsor_name": "Rep. Grothman, Glenn [R-WI-6]", "sponsor_bioguide": "G000576",
        "votes": [("House", "2", "276")]}]


def test_election_entry_links_only_clear_name_matches():
    from pipeline import enrich
    assert enrich.same_person("Ken Paxton", "Warren Kenneth", "Paxton")
    assert not enrich.same_person("Angela Paxton", "Warren Kenneth", "Paxton")
    rows = [
        {"electionLabel": "2026 United States Senate election in Texas",
         "cand": "http://www.wikidata.org/entity/Q1", "candLabel": "Ken Paxton"},
        {"electionLabel": "2026 United States Senate election in Texas",
         "cand": "http://www.wikidata.org/entity/Q2", "candLabel": "John Smith"},
        {"electionLabel": "2026 United States Senate election in West Virginia",
         "cand": "http://www.wikidata.org/entity/Q3", "candLabel": "Ken Paxton"},
    ]
    people = {"TX": [(1, "Warren Kenneth", "Paxton"), (2, "John", "Smith"), (3, "John Q", "Smith")],
              "VA": [(4, "Ken", "Paxton")]}
    # Q2 fits two Texans, so neither is linked; West Virginia is not Virginia.
    assert enrich.election_matches(rows, people) == {1: "Q1"}


def test_parse_bill_reads_a_summary_in_the_newer_layout():
    xml = b"""<billStatus><bill><type>HR</type><number>2</number><congress>118</congress>
      <summaries><summary><actionDate>2023-05-02</actionDate>
        <cdata><text>&lt;p&gt;This bill addresses border security.&lt;/p&gt;</text></cdata>
      </summary></summaries></bill></billStatus>"""
    assert parse_bill(xml)["summary"] == "This bill addresses border security."


def test_occupations_keep_work_and_drop_offices_and_labels():
    from pipeline import enrich
    rows = [{"item": "http://www.wikidata.org/entity/Q1", "itemLabel": "Pat Example", "fec": "S1", "occupationLabel": job}
            for job in ("politician", "lawyer", "ideologue", "governor", "anti-vaccine activist", "rancher", "Q999",
                        "presidential candidate", "political adviser")]
    records, _ = enrich.summarise(rows, {"S1": 7})
    assert records[7]["occupations"] == ["lawyer", "rancher", "political adviser"]
