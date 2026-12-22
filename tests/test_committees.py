from pipeline.committees import seats, short


def test_names_are_short():
    assert short("House Committee on the Judiciary") == "Judiciary"
    assert short("House Committee on House Administration") == "House Administration"
    assert short("Senate Select Committee on Intelligence") == "Select Committee on Intelligence"
    assert short("Joint Economic Committee") == "Joint Economic Committee"


def test_a_subcommittee_is_listed_under_its_committee_and_a_lead_role_is_named():
    committees = [{"name": "House Committee on Agriculture", "thomas_id": "HSAG", "url": "u",
                   "subcommittees": [{"name": "Nutrition", "thomas_id": "03"}]}]
    members = {"HSAG": [{"bioguide": "A1", "title": "Chairman"}, {"bioguide": "B2"}, {"bioguide": "C3", "title": "Ex Officio"}],
               "HSAG03": [{"bioguide": "B2", "title": "Chair"}, {"bioguide": "Z9"}]}
    found = {seat["bioguide"]: (seat["role"], seat["subcommittees"]) for seat in seats(committees, members)}
    assert found == {"A1": ("Chair", []), "B2": (None, ["Nutrition"]), "C3": (None, [])}
