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
    assert (value, reading) == (-0.5, "default") and weight < 1.0          # a no counts for less
    assert vote_evidence("yea", 0.5, "rider", "passage", False)[1] == 0.1  # riders barely count
    assert vote_evidence("yea", 0.5, "main_purpose", "cloture", False)[1] == 0.5
    assert vote_evidence("yea", 0.5, "main_purpose", "passage", True)[1] == 1.5
    for vote, vote_type in (("absent", "passage"), ("present", "passage"), ("yea", "procedural"),
                            ("yea", "amendment")):
        assert vote_evidence(vote, 0.5, "main_purpose", vote_type, False) is None
