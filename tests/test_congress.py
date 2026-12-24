from pipeline.congress import full_name


def test_the_name_a_member_uses():
    assert full_name({"first": "Bernard", "last": "Sanders", "official_full": "Bernard Sanders"}) == "Bernard Sanders"
    assert full_name({"first": "Angus", "last": "King", "suffix": "Jr."}) == "Angus King Jr."
