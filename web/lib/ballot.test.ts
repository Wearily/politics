import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { ballotFor, onBallot, won } from "./ballot.ts";
import { differ, lines, pick } from "./compare.ts";

const read = (file: string) => JSON.parse(readFileSync(new URL(`../public/data/${file}`, import.meta.url), "utf8"));
const { races } = read("races.json");

test("an address gets its statewide races, its House seat and both state seats", () => {
  assert.deepEqual(ballotFor("mi-07", races, read("legislature/mi.json"), { upper: "21", lower: "77" }), ["mi-gov", "mi", "mi-07", "mi-sd-021", "mi-hd-077"]);
});
test("a ZIP code gets no state legislature races, and no other district's seat", () => {
  const ids = ballotFor("mi-07", races, null, { upper: null, lower: null });
  assert.deepEqual(ids, ["mi-gov", "mi", "mi-07"]);
});
test("a district with two positions lists both elections", () => {
  const ids = ballotFor("wa-07", races, read("legislature/wa.json"), { upper: null, lower: "1" });
  assert.deepEqual(ids.filter((id) => id.includes("-hd-")), ["wa-hd-001-p1", "wa-hd-001-p2"]);
});
test("every race a ballot can name has a file", () => {
  for (const race of races) for (const id of ballotFor(race.id, races, null, { upper: null, lower: null }))
    assert.ok(existsSync(new URL(`../public/data/race/${id}.json`, import.meta.url)), id);
});
test("the general ballot leaves out people who lost a primary", () => {
  const { people, round } = onBallot(read("race/mi.json").candidates as { name: string; ballots: string[]; withdrew: boolean; reached: never }[]);
  assert.equal(round, "general");
  assert.ok(people.every((person) => person.ballots.includes("general:")));
  assert.equal(people.filter(won).length, 1);
});
test("winning a primary is not winning the seat", () => {
  assert.equal(won({ reached: { stage: "primary", party: "DEM", votes: 1, share: 1, outcome: "won" } }), false);
});

const axis = (id: string) => ({ id, topic: "t", name: id, a: "", b: "", anchors: [] }) as never;
test("comparing lines up issues and needs two positions to call a difference", () => {
  const rows = lines([{ x: { stated: [-1, 1] }, y: { stated: [0, 1] } }, { x: { record: [0.5, 0.9] } }], [axis("x"), axis("y"), axis("z")]);
  assert.deepEqual(rows.map((row) => [row.axis.id, row.spread]), [["x", 1.5], ["y", null]]);
  assert.deepEqual(rows.filter(differ).map((row) => row.axis.id), ["x"]);
});
test("picking falls back on people with positions", () => {
  const people = [{ id: 1 }, { id: 2, positions: { x: {} } }, { id: 3, positions: { x: {} } }, { id: 4, positions: { x: {} } }];
  assert.deepEqual(pick([], people), [2, 3]);
  assert.deepEqual(pick([1, 4], people), [4, 2]);
  assert.deepEqual(pick([4, 3, 2], people), [4, 3, 2]);
});
