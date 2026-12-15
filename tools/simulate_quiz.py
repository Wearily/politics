"""Test the quiz and matching on made-up voters whose true beliefs are known.

Each voter has a true position on every axis. They answer the way a real
person would: the answer reflects their true position plus some noise, rounded
to one of five options. The quiz never sees the true position, only answers.

Reported: how close the recovered profile is to the truth, and how often the
candidate the quiz ranks first is the one who is truly closest.

Usage: python3 tools/simulate_quiz.py [--voters 500] [--seed 1]
"""

import argparse
import random
import sys
from pathlib import Path
from statistics import correlation, mean

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import bank as bank_module                      # noqa: E402
from engine.match import match                               # noqa: E402
from engine.quiz import ANSWERS, IMPORTANT, Profile, core_questions, next_question, record_answer  # noqa: E402

ANSWER_NOISE = 0.25           # how inconsistent a made-up voter is


def clamp(x: float) -> float:
    return max(-1.0, min(1.0, x))


def bundle_signs(bank) -> dict[str, int]:
    """Which way each axis leans when a person leans toward statement A of
    their topic's core question. Axes the core question does not mention get a
    fixed arbitrary sign: the bank makes no claim about them."""
    signs = {}
    for question in core_questions(bank):
        signs.update(dict(question.loadings))
    for axis_id in bank.axes:
        signs.setdefault(axis_id, 1 if sum(map(ord, axis_id)) % 2 else -1)
    return signs


def make_person(rng: random.Random, bank) -> dict[str, float]:
    """True positions. Views within a topic tend to go together, as real ones
    do, but each axis also varies on its own."""
    signs = bundle_signs(bank)
    truth = {}
    for topic in bank.topics:
        lean = rng.uniform(-1, 1)
        for axis_id in bank.axes_in(topic):
            truth[axis_id] = clamp(0.6 * lean * signs[axis_id] + rng.gauss(0, 0.45))
    return truth


def answer(rng: random.Random, question, truth: dict[str, float]) -> str:
    felt = mean(truth[axis] * loading for axis, loading in question.loadings)
    felt += rng.gauss(0, ANSWER_NOISE)
    return min(ANSWERS, key=lambda name: abs(ANSWERS[name] - felt))


def take_quiz(rng, bank, truth, important, deep: bool) -> Profile:
    profile = Profile.start(bank, {t: IMPORTANT for t in important})
    core = core_questions(bank)
    rng.shuffle(core)
    for question in core:
        record_answer(profile, question, answer(rng, question, truth))
    while deep and len(profile.asked) < len(core) + 25:
        question = next_question(profile, bank)
        if question is None:
            break
        record_answer(profile, question, answer(rng, question, truth))
    return profile


def true_distance(truth, candidate_truth, bank, important) -> float:
    total = weight = 0.0
    for axis_id, axis in bank.axes.items():
        w = IMPORTANT if axis.topic in important else 1.0
        total += w * abs(truth[axis_id] - candidate_truth[axis_id])
        weight += w
    return total / weight


def simulate(voters: int, seed: int, deep: bool, n_candidates: int = 4) -> dict:
    rng = random.Random(seed)
    bank = bank_module.load()
    profile_r, top_hits, questions, regret = [], 0, [], []
    for _ in range(voters):
        truth = make_person(rng, bank)
        important = set(rng.sample(sorted(bank.topics), 4))
        profile = take_quiz(rng, bank, truth, important, deep)
        questions.append(len(profile.asked))

        if deep:    # compare only where the quiz asked: the important topics
            axes = [a for a, axis in bank.axes.items() if axis.topic in important]
        else:
            axes = list(bank.axes)
        profile_r.append(correlation([truth[a] for a in axes], [profile.axis(a).mean for a in axes]))

        candidates = [make_person(rng, bank) for _ in range(n_candidates)]
        data = [{a: {"record": (v, 1.0)} for a, v in c.items()} for c in candidates]
        ranked = max(range(n_candidates), key=lambda i: match(profile, data[i], bank).score)
        closest = min(range(n_candidates), key=lambda i: true_distance(truth, candidates[i], bank, important))
        top_hits += ranked == closest
        distances = [true_distance(truth, c, bank, important) for c in candidates]
        # how much further away the chosen candidate truly is, as a share of the
        # gap between the closest and furthest candidate (0 = perfect choice)
        regret.append((distances[ranked] - min(distances)) / (max(distances) - min(distances)))
    return {"voters": voters, "questions_asked": mean(questions), "regret": mean(regret),
            "profile_correlation": mean(profile_r), "top_match_correct": top_hits / voters}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--voters", type=int, default=500)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    for label, deep in (("core questions only", False), ("core + deeper questions", True)):
        r = simulate(args.voters, args.seed, deep)
        print(f"{label:26} {r['questions_asked']:5.1f} questions | "
              f"profile vs truth r = {r['profile_correlation']:.2f} | "
              f"top match is truly closest {r['top_match_correct']:.0%} | "
              f"regret {r['regret']:.0%}")
    print("(4 made-up candidates per voter; picking at random would be right 25% of the time."
          "\n Regret: how much worse the chosen candidate is than the best, 0% = best, 100% = worst.)")


if __name__ == "__main__":
    main()
