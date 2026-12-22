import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { coreQuestions } from "./quiz.ts";
import type { Answer, Bank } from "./quiz.ts";
import { MOST_SHARED, byImportance, firstPicks, shareText, shareable, topicViews, wrap } from "./results.ts";

const bank: Bank = JSON.parse(readFileSync(new URL("../public/data/bank.json", import.meta.url), "utf8"));
const core = coreQuestions(bank);
const all = (pick: (i: number) => Answer) => core.map((q, i) => [q.id, pick(i)] as [string, Answer]);

test("each topic shows the statement the person picked", () => {
  const views = topicViews(bank, all((i) => (["strong_a", "a", "b", "strong_b"] as const)[i % 4]));
  assert.equal(views.length, core.length);
  assert.deepEqual(views.slice(0, 4).map((view) => [view.text, view.side]),
    [[core[0].a, "much"], [core[1].a, "somewhat"], [core[2].b, "somewhat"], [core[3].b, "much"]]);
});
test("every core question has a topic of its own", () => {
  assert.equal(new Set(core.map((q) => q.topic)).size, bank.topics.length);
});
test("answers that pick no statement are never put in the person's mouth", () => {
  const none = (["between", "neither", "not_sure", "dont_care"] as const);
  const views = topicViews(bank, all((i) => none[i % 4]));
  assert.ok(views.every((view) => view.text === null));
  assert.deepEqual([shareable(views), firstPicks(views, [core[0].topic])], [[], []]);
});
test("a summary starts with what matters most, then the firmest answers", () => {
  const views = topicViews(bank, all((i) => (i === 5 ? "strong_b" : "a")));
  const last = core.at(-1)!.topic;
  const picks = firstPicks(views, [last]);
  assert.deepEqual([picks.length, picks[0], picks[1]], [MOST_SHARED, last, core[5].topic]);
  assert.equal(byImportance(bank.topics, [last])[0].id, last);
});
test("the text version holds only the chosen topics and the link", () => {
  const views = topicViews(bank, all(() => "a")).slice(0, 1);
  assert.equal(shareText(views, "https://x.test/quiz/"), `Where I stand\n\n${views[0].name}: ${core[0].a}\n\nWhere do you stand? https://x.test/quiz/`);
});
test("wrapping keeps every word and the width", () => {
  const rows = wrap(core[0].a, 30, (line) => line.length);
  assert.ok(rows.every((row) => row.length <= 30));
  assert.equal(rows.join(" "), core[0].a);
});
