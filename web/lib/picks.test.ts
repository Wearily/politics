import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { findIssues, pickedAxes, pickedTopics, setPicked, singles } from "./picks.ts";
import type { Bank } from "./quiz.ts";

const bank: Bank = JSON.parse(readFileSync(new URL("../public/data/bank.json", import.meta.url), "utf8"));
const inTopic = (id: string) => bank.axes.filter((axis) => axis.topic === id).map((axis) => axis.id);

test("picking every issue of a topic is picking the topic", () => {
  assert.deepEqual(setPicked(bank, [], inTopic("vets"), true), ["vets"]);
});
test("dropping one issue of a picked topic keeps the others", () => {
  const [gone, ...kept] = inTopic("vets");
  assert.deepEqual(setPicked(bank, ["vets"], [gone], false), kept);
  assert.deepEqual(pickedTopics(bank, kept), ["vets"]);
});
test("single issues are told apart from whole topics", () => {
  const important = ["vets", "guns_carry"];
  assert.deepEqual(singles(bank, important).map((axis) => axis.id), ["guns_carry"]);
  assert.equal(pickedAxes(bank, important).length, inTopic("vets").length + 1);
});
test("search reads names, topics and other words", () => {
  assert.ok(findIssues(bank, "rent").some((axis) => axis.id === "housing_rent"));
  assert.ok(findIssues(bank, "veterans").length >= 2);
  assert.deepEqual(findIssues(bank, "  "), []);
});
test("every group names real issues and every topic has some", () => {
  const ids = new Set(bank.axes.map((axis) => axis.id));
  for (const group of bank.groups!) assert.ok(group.axes.length && group.axes.every((id) => ids.has(id)), group.id);
  for (const topic of bank.topics) assert.ok(inTopic(topic.id).length, topic.id);
});
