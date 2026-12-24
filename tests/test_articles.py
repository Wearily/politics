"""An article's source turned into the text a reader sees and a quote is checked against."""
from pipeline.articles import readable, trim


def test_footnotes_boxes_and_links_go_and_the_sentence_stays():
    source = ("{{Infobox|name={{small|X}}}}\nIn 2022 she signed [[Kentucky Senate Bill 47|Senate Bill 47]],<ref name=a>{{cite web|x}}</ref> "
              "legalizing '''medical''' cannabis.<ref name=\"b\" />\n[[File:x.jpg|thumb|A [[link]] here]]\n{| class=x\n| cell\n|}\nThe end&nbsp;came.")
    assert readable(source) == "In 2022 she signed Senate Bill 47, legalizing medical cannabis.\n\nThe end came."


def test_a_page_keeps_its_lead_and_positions_and_drops_the_rest():
    page = "Lead.\n==Early life==\nBorn.\n==Political positions==\nSupports it.\n==References==\nNone.\n"
    kept = trim(page)
    assert "Lead." in kept and "Supports it." in kept and "Born." not in kept and "References" not in kept
