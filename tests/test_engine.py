import sys
from datetime import date
from pathlib import Path

import pytest

from engine import bank as bank_module
from engine.aggregate import Evidence, aggregate, has_gap
from engine.match import candidate_spread, effective_position, match
from engine.quiz import IMPORTANT, Profile, next_question, record_answer, score

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from simulate_quiz import simulate  # noqa: E402

TODAY = date(2026, 12, 1)
BANK = bank_module.load()


def ev(value, year=2026, confidence=1.0, **kw):
    return Evidence(value=value, confidence=confidence, dated=date(year, 6, 1), **kw)


# ------------------------------------------------------------- aggregation

def test_too_little_evidence_gives_no_position_rather_than_a_guess():
    assert aggregate([], "record", TODAY) is None
    assert aggregate([ev(0.8, confidence=0.3)], "record", TODAY) is None


def test_thin_evidence_lowers_confidence_but_does_not_pull_toward_the_middle():
    thin = aggregate([ev(0.9)], "record", TODAY)
    thick = aggregate([ev(0.9)] * 8, "record", TODAY)
    assert thin.value == pytest.approx(0.9) and thick.value == pytest.approx(0.9)
    assert thin.confidence < 0.5 < thick.confidence


def test_recent_evidence_outweighs_old_and_stated_positions_age_faster():
    items = [ev(-1.0, year=2014), ev(1.0, year=2026)]
    record = aggregate(items, "record", TODAY)
    stated = aggregate(items, "stated", TODAY)
    assert 0 < record.value < stated.value


def test_mixed_and_shifted_flags():
    mixed = aggregate([ev(-1.0), ev(1.0), ev(-1.0), ev(1.0)], "record", TODAY)
    assert mixed.is_mixed and mixed.shifted_from is None
    shifted = aggregate([ev(-0.8, year=2019)] * 4 + [ev(0.6, year=2026)] * 3, "record", TODAY)
    assert shifted.shifted_from == pytest.approx(-0.8)
    steady = aggregate([ev(0.5, year=2019)] * 4 + [ev(0.6, year=2026)] * 3, "record", TODAY)
    assert not steady.is_mixed and steady.shifted_from is None


def test_gap_needs_a_real_difference_and_confidence_on_both_sides():
    record = aggregate([ev(-0.7)] * 6, "record", TODAY)
    stated_far = aggregate([ev(0.4)] * 6, "stated", TODAY)
    stated_near = aggregate([ev(-0.4)] * 6, "stated", TODAY)
    stated_thin = aggregate([ev(0.4)], "stated", TODAY)
    assert has_gap(record, stated_far)
    assert not has_gap(record, stated_near)
    assert not has_gap(record, stated_thin)
    assert not has_gap(record, None)


# -------------------------------------------------------------------- quiz

def test_an_answer_moves_its_axis_and_raises_certainty():
    profile = Profile.start(BANK)
    record_answer(profile, BANK.questions["q_econ_trade"], "strong_a")
    trade = profile.axis("econ_trade")
    assert trade.mean < -0.8 and trade.certainty > 0.8
    assert profile.axis("guns_carry").mean == 0 and profile.axis("guns_carry").certainty == 0


def test_an_answer_also_nudges_axes_linked_by_the_core_question():
    # The economy core question pairs "raise top taxes" (pole a) with
    # "stronger rules" (pole a), so one leans the other the same way, less strongly.
    profile = Profile.start(BANK)
    record_answer(profile, BANK.questions["q_econ_top_tax"], "strong_a")
    tax, rules = profile.axis("econ_top_tax"), profile.axis("econ_regulation")
    assert tax.mean < rules.mean < 0
    assert 0 < rules.certainty < tax.certainty


def test_contradictory_answers_cancel_out():
    profile = Profile.start(BANK)
    record_answer(profile, BANK.questions["q_repro_legality"], "strong_a")
    record_answer(profile, BANK.questions["q_repro_core"], "strong_b")
    assert abs(profile.axis("repro_legality").mean) < 0.45


def test_not_sure_changes_nothing_and_dont_care_removes_the_axis():
    profile = Profile.start(BANK)
    record_answer(profile, BANK.questions["q_justice_death"], "not_sure")
    assert profile.axis("justice_death").certainty == 0 and not profile.axis("justice_death").ignored
    record_answer(profile, BANK.questions["q_justice_death"], "dont_care")
    assert profile.axis("justice_death").ignored


def test_next_question_goes_to_topics_the_person_cares_about_and_never_repeats():
    profile = Profile.start(BANK, {"guns": IMPORTANT})
    seen = []
    for _ in range(4):
        question = next_question(profile, BANK)
        seen.append(question)
        record_answer(profile, question, "a")
    assert {q.topic for q in seen} == {"guns"} and len({q.id for q in seen}) == 4


def test_race_quiz_skips_axes_the_candidates_agree_on():
    profile = Profile.start(BANK)
    spread = {axis: 0.0 for axis in BANK.axes} | {"tech_ai": 0.8}
    assert next_question(profile, BANK, spread).id == "q_tech_ai"
    assert score(profile, BANK.questions["q_guns_carry"], spread, BANK) == 0
    assert next_question(profile, BANK, {axis: 0.0 for axis in BANK.axes}) is None


# ---------------------------------------------------------------- matching

def answered(**answers):
    profile = Profile.start(BANK)
    for question_id, answer in answers.items():
        record_answer(profile, BANK.questions[question_id], answer)
    return profile


def test_record_is_used_when_confident_otherwise_stated():
    assert effective_position({"record": (0.5, 0.9), "stated": (-0.5, 0.9)}).kind == "record"
    assert effective_position({"record": (0.5, 0.2), "stated": (-0.5, 0.9)}).kind == "stated"
    assert effective_position({"record": (0.5, 0.2)}).kind == "record"
    assert effective_position({}) is None and effective_position(None) is None


def test_agreement_and_disagreement_score_high_and_low():
    profile = answered(q_econ_trade="strong_a", q_guns_carry="strong_b")
    full = {axis: {"record": (0.0, 1.0)} for axis in BANK.axes}
    same = full | {"econ_trade": {"record": (-1.0, 1.0)}, "guns_carry": {"record": (1.0, 1.0)}}
    opposite = full | {"econ_trade": {"record": (1.0, 1.0)}, "guns_carry": {"record": (-1.0, 1.0)}}
    assert match(profile, same, BANK).score > 0.9
    assert match(profile, opposite, BANK).score < 0.2
    assert match(profile, same, BANK).topics["guns"].score > match(profile, opposite, BANK).topics["guns"].score


def test_topics_the_person_cares_about_count_for_more():
    candidate = {axis: {"record": (0.0, 1.0)} for axis in BANK.axes} | {
        "econ_trade": {"record": (-1.0, 1.0)},          # agrees on trade
        "guns_carry": {"record": (-1.0, 1.0)},          # disagrees on carry
    }
    def run(importance):
        profile = Profile.start(BANK, importance)
        record_answer(profile, BANK.questions["q_econ_trade"], "strong_a")
        record_answer(profile, BANK.questions["q_guns_carry"], "strong_b")
        return match(profile, candidate, BANK).score
    assert run({"econ": IMPORTANT}) > run({}) > run({"guns": IMPORTANT})


def test_low_coverage_is_labelled_and_too_few_shared_issues_shows_no_number():
    profile = answered(q_econ_core="a", q_econ_trade="strong_a", q_guns_carry="b", q_health_coverage="a")
    one_axis = {"econ_trade": {"stated": (-1.0, 0.8)}}
    half = {axis: {"stated": (0.0, 0.8)} for i, axis in enumerate(BANK.axes) if i % 3 == 0} | one_axis
    result = match(profile, one_axis, BANK)
    assert result.score is None and result.limited and result.topics["econ"].score > 0.9
    result = match(profile, half, BANK)
    assert result.score is not None and result.limited and result.used_stated >= 1


def test_candidate_spread_is_zero_where_they_agree():
    a = {"econ_trade": {"record": (-0.8, 1.0)}, "guns_carry": {"record": (0.5, 1.0)}}
    b = {"econ_trade": {"record": (0.8, 1.0)}, "guns_carry": {"record": (0.5, 1.0)}}
    spread = candidate_spread([a, b], BANK)
    assert spread["econ_trade"] == pytest.approx(0.8) and spread["guns_carry"] == 0 and spread["tech_ai"] == 0


# -------------------------------------------------------------- simulation

def test_made_up_voters_are_recovered_and_matched_well():
    deep = simulate(voters=120, seed=3, deep=True)
    core = simulate(voters=120, seed=3, deep=False)
    assert deep["profile_correlation"] > 0.8
    assert deep["regret"] < 0.2 and deep["top_match_correct"] > 0.5
    assert core["regret"] < 0.35 and core["top_match_correct"] > 0.35      # random is 0.25
    assert deep["regret"] < core["regret"]


def test_published_bank_is_up_to_date():
    """The file the website reads must match data/*.yaml."""
    import json
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "tools"))
    import export_bank
    assert json.loads(export_bank.BANK_FILE.read_text()) == export_bank.bank_json()
    assert json.loads(export_bank.EXAMPLE_FILE.read_text()) == json.loads(json.dumps(export_bank.example()))


def test_neither_sits_between_the_statements_but_loosely():
    """Turning down both statements pulls toward the middle of the pair, by
    less than "in between" does, and leaves more doubt than it."""
    from engine import bank as bank_module, quiz
    bank = bank_module.load()
    question = next(q for q in bank.questions.values() if not q.core and not q.narrows and len(q.axes) == 1)
    axis = next(iter(question.axes))
    results = {}
    for answer in ("between", "neither", "not_sure"):
        profile = quiz.Profile.start(bank)
        profile.mean[profile.order.index(axis)] = 0.8
        quiz.record_answer(profile, question, answer)
        results[answer] = profile.axis(axis)
    assert results["between"].mean < results["neither"].mean < results["not_sure"].mean
    assert results["between"].variance < results["neither"].variance < results["not_sure"].variance
