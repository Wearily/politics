"""What a bill's last line of history says the governor did."""
import pytest

from pipeline.governors import action_of


@pytest.mark.parametrize("line, found", [
    ("Signed by Governor", ("signed", False)),
    ("Signed by Gov. 7/1/2025", ("signed", False)),
    ("Approved by the Governor.\rChapter 12.", ("signed", False)),
    ("Vetoed by the Governor.", ("vetoed", False)),
    ("Veto V7", ("vetoed", False)),
    ("Veto Overridden", ("vetoed", True)),
    ("Failed to Override Veto", ("vetoed", False)),
    ("Failed to pass notwithstanding the objections of the Governor pursuant to Joint Rule 82", ("vetoed", False)),
    ("Partial veto failed to pass notwithstanding the objections of the Governor", None),
    ("Became Law Without Signature", None),
    ("Chapter 5.", None), ("Act No. 5 of 2025", None), ("Transmit to Governor", None),
    ("REFERRED TO COMMITTEE ON GOVERNMENT OPERATIONS", None), (None, None),
])
def test_only_what_the_line_says_outright(line, found):
    assert action_of(line) == found
