import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ACTIONS, DEBATE_WEIGHT, NO_REACH, PARTY_BREAK, RECORD_HALVES, STATED_HALVES, agreement } from "./method.ts";
import { LIMITED_COVERAGE, MIN_COMPARED, match } from "./match.ts";
import { recordAnswer, start } from "./quiz.ts";
import type { Bank } from "./quiz.ts";

const code = (file: string) => readFileSync(new URL(`../../${file}`, import.meta.url), "utf8");
const number = (text: string, pattern: RegExp) => Number(text.match(pattern)?.[1]);

test("the numbers on the How page are the ones the scoring uses", () => {
  const score = code("pipeline/score_record.py");
  for (const { key, weight } of ACTIONS) assert.equal(number(score, new RegExp(`ACTION_WEIGHT.*"${key}": ([\\d.]+)`)), weight, key);
  assert.equal(number(score, /BROKE_WITH_PARTY_BONUS = ([\d.]+)/), PARTY_BREAK);
  assert.equal(number(score, /NAY_REACH = ([\d.]+)/), NO_REACH);
  assert.equal(number(score, /"cloture": ([\d.]+)/), DEBATE_WEIGHT);
  const aggregate = code("engine/aggregate.py");
  assert.equal(number(aggregate, /"record": ([\d.]+)/), RECORD_HALVES);
  assert.equal(number(aggregate, /"stated": ([\d.]+)/), STATED_HALVES);
  const python = code("engine/match.py");
  assert.equal(number(python, /MIN_COMPARED = (\d+)/), MIN_COMPARED);
  assert.equal(number(python, /LIMITED_COVERAGE = ([\d.]+)/), LIMITED_COVERAGE);
});

test("the page's example reads one issue the way a real match does", () => {
  const bank = JSON.parse(readFileSync(new URL("../public/data/bank.json", import.meta.url), "utf8")) as Bank;
  const axes = bank.axes.filter((axis) => axis.topic === bank.axes[0].topic).slice(0, 3);
  const profile = start(bank);
  for (const axis of axes) recordAnswer(profile, bank.questions.find((q) => !q.core && !q.span && Object.keys(q.axes)[0] === axis.id)!, "strong_a");
  for (const axis of axes) profile.mean[profile.index.get(axis.id)!] = -0.5;
  const result = match(profile, Object.fromEntries(axes.map((axis) => [axis.id, { record: [1, 0.9] as [number, number] }])), bank);
  assert.ok(Math.abs(result.score! - agreement(-0.5, 1)) < 1e-9);
});
