from engine import bank as bank_module
from pipeline.label_bills import (AxisLabel, BillLabel, Provision, reconcile, system_prompt, to_labels,
                                  user_prompt)
from pipeline.score_record import vote_evidence

BANK = bank_module.load()


def bill(kind="focused", **provisions):
    """bill(p1=("main_purpose", {"econ_trade": (2, "high")}))"""
    return BillLabel(kind=kind, provisions=[
        Provision(summary=name, role=role,
                  axes=[AxisLabel(axis_id=a, position=p, confidence=c) for a, (p, c) in axes.items()])
        for name, (role, axes) in provisions.items()])


def test_the_flipped_prompt_reverses_every_axis_and_nothing_else():
    plain, flipped = system_prompt(BANK, False), system_prompt(BANK, True)
    first = BANK.axes["econ_trade"].anchors
    assert f"  1. {first[0]}" in plain and f"  5. {first[4]}" in plain
    assert f"  1. {first[4]}" in flipped and f"  5. {first[0]}" in flipped
    assert sorted(plain.splitlines()[:40]) == sorted(flipped.splitlines()[:40])   # same instructions
    assert system_prompt(BANK, False) == plain                                    # stable, so cacheable


def test_the_prompt_names_no_party_and_no_person():
    text = system_prompt(BANK, False).lower() + user_prompt("A bill", "Does a thing.").lower()
    for word in ("democrat", "republican", "liberal", "conservative", "left-wing", "right-wing"):
        assert word not in text


def test_labels_are_put_back_on_the_real_scale():
    answer = bill(p=("main_purpose", {"econ_trade": (2, "high"), "made_up_axis": (1, "high")}))
    assert [(l.axis_id, l.value) for l in to_labels(answer, BANK, flipped=False)] == [("econ_trade", -0.5)]
    assert [(l.axis_id, l.value) for l in to_labels(answer, BANK, flipped=True)] == [("econ_trade", 0.5)]


def test_runs_that_agree_are_averaged_and_marked_agreed():
    first = bill(p=("main_purpose", {"econ_trade": (4, "high")}))
    second = bill(p=("main_purpose", {"econ_trade": (1, "medium")}))       # flipped: 1 means +1.0
    result = reconcile(first, second, BANK)
    (label, agreed), = result.labels
    assert agreed and label.value == 0.75 and label.confidence == 0.7 and result.disagreements == []


def test_runs_that_disagree_are_flagged_and_not_agreed():
    first = bill(p=("main_purpose", {"econ_trade": (4, "high"), "guns_carry": (1, "high")}))
    second = bill(p=("main_purpose", {"econ_trade": (4, "high"), "tech_ai": (2, "high")}))
    result = reconcile(first, second, BANK)
    assert [agreed for _, agreed in result.labels] == [False, False]
    assert len(result.disagreements) == 3          # trade differs, carry only first, AI only second


def test_a_different_provision_split_still_matches_on_the_axis():
    first = bill(a=("main_purpose", {"econ_trade": (5, "high")}))
    second = bill(a=("rider", {"econ_trade": (5, "high")}), b=("main_purpose", {"econ_trade": (1, "high")}))
    (label, agreed), = reconcile(first, second, BANK).labels
    assert agreed and label.value == 1.0           # compared with the second run's main provision


def test_disagreeing_about_the_kind_of_bill_means_it_is_not_scored():
    result = reconcile(bill(kind="focused"), bill(kind="package"), BANK)
    assert result.kind == "package" and result.disagreements


def test_how_votes_become_evidence():
    assert vote_evidence("yea", 0.5, "main_purpose", "passage", False) == (0.5, 1.0, "supported")
    value, weight, reading = vote_evidence("nay", 0.5, "main_purpose", "passage", False)
    assert (value, reading) == (-0.25, "default") and weight < 1.0         # a no counts for less, and reaches half as far
    assert vote_evidence("yea", 0.5, "rider", "passage", False)[1] == 0.1  # riders barely count
    assert vote_evidence("yea", 0.5, "main_purpose", "cloture", False)[1] == 0.5
    assert vote_evidence("yea", 0.5, "main_purpose", "passage", True)[1] == 1.5
    # a yes to killing the bill is a no to the bill
    assert vote_evidence("yea", 0.5, "main_purpose", "against", False) == vote_evidence("nay", 0.5, "main_purpose", "passage", False)
    assert vote_evidence("nay", 0.5, "main_purpose", "against", False) == vote_evidence("yea", 0.5, "main_purpose", "passage", False)
    for vote, vote_type in (("absent", "passage"), ("present", "passage"), ("yea", "procedural"),
                            ("yea", "amendment")):
        assert vote_evidence(vote, 0.5, "main_purpose", vote_type, False) is None


# ---- the model provider layer

from pipeline import model as model_module  # noqa: E402
from pipeline.label_bills import Usage, ask  # noqa: E402
from pipeline.model import Prices, Tokens  # noqa: E402


class FakeReader:
    name = "fake:model"
    prices = Prices(1.0, 10.0, 0.1, 0.0)

    def __init__(self, answer):
        self.answer, self.seen = answer, []

    def read(self, instructions, document, shape):
        self.seen.append((instructions, document, shape))
        return self.answer, Tokens(input=100, cache_read=900, output=50)


def test_ask_goes_through_any_provider_and_counts_tokens():
    bank = bank_module.load()
    answer = BillLabel(kind="focused", provisions=[])
    reader, usage = FakeReader(answer), Usage()
    assert ask(reader, bank, "A title", "A summary", flipped=False, usage=usage) is answer
    assert ask(reader, bank, "A title", "A summary", flipped=True, usage=usage) is answer
    first, second = reader.seen
    assert first[0] != second[0] and first[1] == second[1] and first[2] is BillLabel
    assert "Sponsor" not in first[1]
    assert usage.calls == 2 and usage.tokens.cache_read == 1800
    assert abs(reader.prices.dollars(usage.tokens) - (200 * 1 + 100 * 10 + 1800 * 0.1) / 1e6) < 1e-12


def test_provider_follows_the_key_that_is_set(monkeypatch):
    for name in ("MODEL_PROVIDER", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    try:
        model_module.provider()
        assert False, "should stop when no key is set"
    except SystemExit:
        pass
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert model_module.provider() == "anthropic"
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert model_module.provider() == "openai"
    monkeypatch.setenv("MODEL_PROVIDER", "anthropic")
    assert model_module.provider() == "anthropic"


def test_answer_shape_is_accepted_by_openai_strict_mode():
    from openai.lib._pydantic import to_strict_json_schema
    schema = to_strict_json_schema(BillLabel)
    assert schema["additionalProperties"] is False and set(schema["required"]) == {"kind", "provisions"}


# ---- back test

def test_backtest_agrees_when_positions_follow_the_outside_score():
    from pipeline.backtest import axis_agreement, correlation, distance_agreement
    outside = {i: (i - 5) / 5 for i in range(11)}
    positions = {i: {"tracks": outside[i] * 0.8, "flipped": -outside[i], "flat": 0.2,
                     "noise": [0.3, -0.9, 0.1, 0.8, -0.2, 0.0, 0.6, -0.7, 0.4, -0.1, 0.2][i],
                     "a": outside[i], "b": outside[i] / 2} for i in outside}
    axes = axis_agreement(positions, outside)
    assert axes["tracks"]["r"] == 1.0 and axes["flipped"]["r"] == -1.0      # direction does not matter
    assert axes["flat"]["r"] is None and abs(axes["noise"]["r"]) < 0.3
    assert distance_agreement(positions, outside)["r"] > 0.9
    assert correlation([1, 2], [1, 2]) is None


def test_a_quote_must_be_word_for_word_on_its_page():
    from pipeline.stated import missing_quotes
    pages = {"https://example.test/plan": "We will\n  cut red tape   and build homes."}
    good = {"url": "https://example.test/plan", "quote": "cut red tape and build homes"}
    bad = {"url": "https://example.test/plan", "quote": "cut taxes and build homes"}
    assert missing_quotes([good, bad], pages) == [bad]


def test_two_readings_keep_only_what_both_found():
    from pipeline.stated import agreeing
    first = [{"person_id": 1, "axis_id": "econ_labor", "position": 5, "confidence": "high", "quote": "a"},
             {"person_id": 1, "axis_id": "guns_carry", "position": 1, "confidence": "high", "quote": "b"},
             {"person_id": 1, "axis_id": "tech_ai", "position": 2, "confidence": "medium", "quote": "c"}]
    second = [{"person_id": 1, "axis_id": "econ_labor", "position": 4, "confidence": "medium", "quote": "x"},
              {"person_id": 1, "axis_id": "guns_carry", "position": 4, "confidence": "high", "quote": "y"},
              {"person_id": 2, "axis_id": "tech_ai", "position": 2, "confidence": "high", "quote": "z"}]
    kept = agreeing(first, second)
    assert [(item["axis_id"], item["position"], item["confidence"], item["quote"]) for item in kept] == [
        ("econ_labor", 4, "medium", "a")]
