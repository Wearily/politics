import pytest

from pipeline.names import match_key, parse_fec_name


@pytest.mark.parametrize("raw, full", [
    ("TUBERVILLE, THOMAS H", "Thomas H Tuberville"),
    ("COLLINS, SUSAN M.", "Susan M Collins"),
    ("MCMORROW, MALLORY", "Mallory McMorrow"),
    ("EL-SAYED, ABDUL", "Abdul El-Sayed"),
    ("O'ROURKE, ROBERT BETO", "Robert Beto O'Rourke"),
    ("PAXTON, WARREN KENNETH JR", "Warren Kenneth Paxton Jr."),
    ("COYNE, JOHN F III", "John F Coyne III"),
    ("HEIKES, GERALD L (JERRY)", "Gerald L Heikes"),
    ("CASSITY, R.O.", "R.O. Cassity"),
    ("MURPHY, JUSTIN MICHAEL LL.M.", "Justin Michael Murphy"),
    ("SMITH JR, JOHN MR.", "John Smith Jr."),
    ("JANE DOE", "Jane Doe"),
])
def test_parse_fec_name(raw, full):
    assert parse_fec_name(raw).full == full


def test_match_key_ignores_middle_names_case_and_accents():
    assert match_key("Joshua Joseph", "Weil") == match_key("JOSHUA", "weil")
    assert match_key("José", "Núñez") == match_key("Jose", "Nunez")
    assert match_key("Dan", "Sullivan") != match_key("Daniel", "Sullivan")
