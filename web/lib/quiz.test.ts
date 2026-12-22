// Checks the browser scoring code against a run of the Python engine
// (written by tools/export_bank.py).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { axisEstimate, coreQuestions, nextQuestion, recordAnswer, replay, start } from "./quiz.ts";
import type { Answer, Bank } from "./quiz.ts";

const read = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const bank: Bank = read("../public/data/bank.json");
const example = read("./quiz.example.json");
const answers: [string, Answer][] = example.answers;

test("picks the same questions as the Python engine", () => {
  const byId = new Map(bank.questions.map((q) => [q.id, q]));
  const profile = start(bank);
  const core = coreQuestions(bank);
  assert.equal(core.length, example.core_count);
  answers.forEach(([questionId, answer], i) => {
    if (i === example.core_count) profile.importance = example.importance;
    const expected = i < example.core_count ? core[i] : nextQuestion(profile, bank);
    assert.equal(expected?.id, questionId, `question ${i + 1}`);
    recordAnswer(profile, byId.get(questionId)!, answer);
  });
});

test("reaches the same position on every axis", () => {
  const profile = replay(bank, answers, example.importance);
  for (const [axisId, want] of Object.entries<any>(example.axes)) {
    const got = axisEstimate(profile, axisId);
    assert.ok(Math.abs(got.mean - want.mean) < 1e-9, `${axisId} mean`);
    assert.ok(Math.abs(got.variance - want.variance) < 1e-9, `${axisId} variance`);
    assert.equal(got.ignored, want.ignored, `${axisId} ignored`);
  }
});

test("an unanswered quiz knows nothing", () => {
  const profile = start(bank);
  for (const axis of bank.axes) assert.equal(axisEstimate(profile, axis.id).certainty, 0);
});

import { candidateSpread, match } from "./match.ts";

const close = (got: number | null, want: number | null, what: string) =>
  want === null ? assert.equal(got, null, what) : assert.ok(got !== null && Math.abs(got - want) < 1e-9, what);

test("matches candidates the same way as the Python engine", () => {
  const profile = replay(bank, answers, example.importance);
  example.candidates.forEach((candidate: any, i: number) => {
    const got = match(profile, candidate, bank), want = example.matches[i];
    close(got.score, want.score, `candidate ${i} score`);
    close(got.coverage, want.coverage, `candidate ${i} coverage`);
    assert.equal(got.limited, want.limited);
    assert.equal(got.usedRecord, want.used_record);
    assert.equal(got.usedStated, want.used_stated);
    for (const [topic, expected] of Object.entries<any>(want.topics)) {
      close(got.topics[topic].score, expected.score, `candidate ${i} ${topic}`);
      close(got.topics[topic].coverage, expected.coverage, `candidate ${i} ${topic} coverage`);
    }
  });
});

test("the race quiz asks about what separates the candidates", () => {
  const profile = replay(bank, answers, example.importance);
  const spread = candidateSpread(example.candidates, bank);
  for (const [axisId, want] of Object.entries<number>(example.spread)) close(spread[axisId], want, `spread ${axisId}`);
  assert.equal(nextQuestion(profile, bank, 0.02, spread)?.id ?? null, example.race_question);
});

test("the belief map keeps people the right distance apart", async () => {
  const { gap, gaps, layout } = await import("./map.ts");
  assert.equal(gap({ a: 1, b: 0 }, { a: 0, b: 0 }), null);                 // too few shared axes to compare
  const people = [{ a: -1, b: -1, c: -1 }, { a: 0, b: 0, c: 0 }, { a: 1, b: 1, c: 1 }, { a: -1, b: 1, c: 0 }];
  const distance = gaps(people);
  const points = layout(distance);
  const flat = (i: number, j: number) => Math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1]);
  assert.ok(Math.abs(flat(0, 2) - 2) < 0.05 && Math.abs(flat(0, 1) - 1) < 0.1);    // the far pair stays far, the near pair near
  assert.ok(flat(3, 1) > 0.3);                                                    // the fourth is off that line
});

import { withRaceIssues } from "./quiz.ts";

test("a race's own issue joins the bank for that race only", () => {
  const axis = { id: "race_2026_wa_dam", topic: "race", name: "Dams", a: "Remove", b: "Keep", anchors: ["1", "2", "3", "4", "5"] };
  const question = { id: "q_race_2026_wa_dam", topic: "race", core: false, a: "Out", b: "Stay", axes: { [axis.id]: 1 } };
  const local = withRaceIssues(bank, [{ axis, question, why: "", sources: [] }]);
  assert.equal(local.axes.length, bank.axes.length + 1);
  assert.equal(withRaceIssues(bank, []), bank);
  const profile = replay(local, [[question.id, "strong_a"]]);
  assert.ok(axisEstimate(profile, axis.id).mean < -0.5);
  // The same answers against the national bank: the race's question is simply not there.
  assert.equal(replay(bank, [[question.id, "strong_a"]]).asked.length, 0);
});

test("Neither sits between the statements, more loosely than In between", () => {
  const question = bank.questions.find((q) => !q.core && !q.span && Object.keys(q.axes).length === 1)!;
  const axisId = Object.keys(question.axes)[0];
  const after = (answer: Answer) => {
    const profile = start(bank);
    profile.mean[profile.index.get(axisId)!] = 0.8;
    recordAnswer(profile, question, answer);
    return axisEstimate(profile, axisId);
  };
  assert.ok(after("between").mean < after("neither").mean && after("neither").mean < after("not_sure").mean);
  assert.ok(after("between").variance < after("neither").variance);
});

test("the opening quiz is as long as the pages assume", async () => {
  const { CORE } = await import("./store.ts");
  assert.equal(coreQuestions(bank).length, CORE);
});
