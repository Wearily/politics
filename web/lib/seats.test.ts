import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { seatAnchor, seatGroups } from "./seats.ts";

const read = (file: string) => JSON.parse(readFileSync(new URL(`../public/${file}`, import.meta.url), "utf8"));
type Row = { district: string };
const everything = read("data/legislatures.json").flatMap(({ state }: { state: string }) =>
  read(`data/legislature/${state.toLowerCase()}.json`).chambers.map((chamber: { key: string; members: Row[]; races?: Row[] }) => {
    const drawn: string[] = read(`maps/sld/${state.toLowerCase()}-${chamber.key}.json`).features.map((f: { properties: Row }) => f.properties.district);
    return { at: `${state} ${chamber.key}`, drawn, members: chamber.members, ...seatGroups(state, chamber.key, drawn, chamber.members, chamber.races ?? []) };
  }));

test("every state's members and elections land on its map, but for seats no map draws", () => {
  assert.equal(everything.length, 99);
  const missing = Object.fromEntries(everything.filter((c: { undrawn: string[] }) => c.undrawn.length).map((c: { at: string; undrawn: string[] }) => [c.at, c.undrawn.length]));
  assert.deepEqual(missing, { "ME lower": 2, "NH lower": 39 });      // tribal seats; districts laid over others
});
test("no two districts of a chamber share an address, and no one is lost", () => {
  for (const c of everything) {
    assert.equal(c.groups.length, c.drawn.length, c.at);
    const placed = c.groups.reduce((sum: number, g: { members: Row[] }) => sum + g.members.length, 0);
    assert.equal(placed + c.members.filter((m: Row) => c.undrawn.includes(m.district)).length, c.members.length, c.at);
  }
});
test("spellings of one district agree", () => {
  assert.equal(seatAnchor("MA", "upper", "Norfolk, Plymouth and Bristol"), seatAnchor("MA", "upper", "Norfolk-Plymouth-Bristol"));
  assert.equal(seatAnchor("ID", "lower", "10A"), "seat-lower-10");
  assert.equal(seatAnchor("MN", "lower", "10A"), "seat-lower-10a");
});
