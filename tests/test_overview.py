"""Reading the national page of an election that is years off."""
from pipeline import overview

PAGE = """
{| class="wikitable"
! State !! Senator
|-
! [[2028 United States Senate election in Ohio|Ohio]]
| [[Ann Example]]
| {{party shading/Democratic}} | Democratic
| 2026 (special)
| Incumbent running.<ref>x</ref>
| {{Plainlist|
* {{Party stripe|Democratic Party (US)}}[[Ann Example]] (Democratic)
* {{Party stripe|Republican Party (US)}}Bo Sample (Republican)
}}
|-
! [[2028 United States Senate election in Idaho|Idaho]]
| {{sortname|Cy|Guess|}}
| {{party shading/Republican}} | Republican
| 2022
| Incumbent retiring.
| ''TBD''
|-
! [[Something else]]
| Not a seat
|}
"""


def test_a_row_gives_the_holder_their_plans_and_who_has_announced():
    ohio, idaho = overview.read(PAGE)
    assert (ohio.state, ohio.district, ohio.special, ohio.plans, ohio.holder.name) == ("OH", None, False, "running", "Ann Example")
    assert [(p.name, p.article) for p in ohio.candidates] == [("Ann Example", "Ann Example"), ("Bo Sample", None)]
    assert (idaho.state, idaho.plans, idaho.holder.name, idaho.candidates) == ("ID", "retiring", "Cy Guess", [])


def test_a_district_heading_gives_its_number():
    assert overview.seat_of("! {{ushr|Michigan|7|X}}") == ("MI", "07", False)
    assert overview.seat_of("! {{ushr|Alaska|AL|X}}") == ("AK", "00", False)
    assert overview.seat_of("! Total") is None


def test_a_later_year_is_part_of_the_address():
    from pipeline import publish
    assert publish.slug("MI", False, "07", "us_house", 2026) == "mi-07"
    assert publish.slug("MI", False, "07", "us_house", 2028) == "mi-07-2028"
    assert publish.slug("US", False, None, "us_president", 2028) == "president-2028"
