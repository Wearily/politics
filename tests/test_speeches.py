"""Finding what one member said on a page of the Congressional Record, and nothing else."""
from pipeline.speeches import SKIP, pick, said_by, words_of
from pipeline.stated import agreeing

PAGE = """<html><body><pre>
[Congressional Record Volume 172, Number 98]
                             CLIMATE CHANGE

  Mr. EXAMPLE of Ohio. Mr. President, we must lower the price of insulin for low-
income families in Ohio.

[[Page S2717]]

  I support the bill, and I urge my colleagues to vote for it.
  I ask unanimous consent that the letter be ordered to be printed in the Record.
  There being no objection, the material was as follows:
  We should repeal every drug price rule.
  The PRESIDING OFFICER (Mr. Other). Without objection, it is so ordered. I oppose it.
  Ms. SECOND. Mr. President, I oppose the bill.
  Mr. EXAMPLE of Ohio. I yield the floor.
</pre></body></html>"""


def test_only_the_members_own_words_are_kept():
    assert said_by(PAGE, "Mr. EXAMPLE of Ohio") == [
        ["Mr. President, we must lower the price of insulin for low-income families in Ohio.", "I support the bill, and I urge my colleagues to vote for it."],
        ["I yield the floor."]]
    assert said_by(PAGE, "Ms. SECOND") == [["Mr. President, I oppose the bill."]]
    assert said_by(PAGE, None) == []


def test_tributes_and_housekeeping_are_not_opened():
    assert SKIP.search("RECOGNIZING ARIANA TONER") and SKIP.search("ORDERS FOR THURSDAY, JUNE 11, 2026") and SKIP.search("Cloture Motion (Executive Session)")
    assert not SKIP.search("SOCIAL SECURITY") and not SKIP.search("Economy (Executive Session)")


def test_a_paragraph_is_read_only_when_it_is_on_an_issue_and_takes_a_side():
    words = words_of()
    on_issue = "I believe we must protect Social Security, and I will oppose any cut to the retirement benefits people paid for all their lives. " * 2
    story = "Social Security began in 1935 and pays about seventy million people each month, most of them over the age of sixty-five, by law. " * 2
    chosen = pick([("g1", "2026-06-10", [on_issue.strip()]), ("g2", "2026-06-11", [story.strip()])], words)
    assert [passage["granule"] for passage in chosen] == ["g1"]


def test_two_readers_must_agree_on_the_same_passage():
    one = {"person_id": "s1", "axis_id": "econ_trade", "position": 2, "confidence": "high", "quote": "x"}
    assert not agreeing([one], [{**one, "person_id": "s2"}])
    assert agreeing([one], [{**one, "position": 3}])[0]["position"] == 3
