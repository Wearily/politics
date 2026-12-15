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
