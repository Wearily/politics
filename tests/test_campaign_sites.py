from pipeline import campaign_sites as sites
from pipeline.stated import missing_quotes

PAGE = """<html><head><title>Lee</title><script>var a = "issues";</script></head><body><nav><a href="/shop">Shop</a></nav>
<a class="x" href="/issues/">Issues</a> <a href='https://www.lee.com/issues/health-care?x=1#top'>Health <b>care</b></a>
<a href="/where-lee-stands">Read more</a> <a href="/privacy-policy">Privacy policy</a> <a href="https://other.org/issues">Friends</a>
<a href="/plan">My plan</a> <a href="/donate-plan">Donate</a><p>I will vote to cap the price of insulin&nbsp;at $35.</p><p>Join us</p><p>Join us</p></body></html>"""


def test_only_its_own_issue_pages_are_followed():
    assert sites.issue_links(PAGE, "https://lee.com/") == [
        "https://lee.com/issues/", "https://www.lee.com/issues/health-care", "https://lee.com/where-lee-stands", "https://lee.com/plan"]


def test_words_without_scripts_menus_or_repeats():
    text = sites.readable(PAGE)
    assert "I will vote to cap the price of insulin at $35." in text and "Shop" not in text and "var a" not in text
    assert text.count("Join us") == 1


def test_only_the_lines_around_a_quote_are_kept():
    lines = ["Menu", "I will cap the price", "of insulin.", "Other words", "End the tax on tips."]
    kept = sites.around(lines, ["cap the price of insulin", "End the tax on tips."])
    assert kept == "I will cap the price\nof insulin.\nEnd the tax on tips."
    assert not missing_quotes([{"quote": "cap the price of insulin", "url": "u"}], {"u": kept})


def test_the_guide_speaks_of_candidates_not_speakers():
    assert "candidate's OWN position" in sites.GUIDE and "speaker" not in sites.GUIDE
