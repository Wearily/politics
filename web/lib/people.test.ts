import { test } from "node:test";
import assert from "node:assert/strict";
import { fromAddress, nearly, searchPeople, seatOf, standingLabel, toAddress } from "./people.ts";
import type { Row } from "./people.ts";
import { readFileSync } from "node:fs";
import { seatAnchor } from "./seats.ts";
import { find, seatAsked } from "./find.ts";

const rows: Row[] = [
  [1, "Bernie Sanders", "vt", "IND", 1], [2, "Sarah Sanders", "ar-gov", "REP", 3], [3, "José Ramírez Jr.", "tx-hd-077", "DEM", 0],
  [4, "Ann O'Neil", "legislature-mi-lower-77", "REP", 1], [5, "Sandy Lee", "mi-07", "DFL", 2], [6, "Pat Vance", "president-2028", "", 0],
];
const names = (filters: object) => searchPeople(rows, filters).rows.map((row) => row[0]);

test("seats are read from either kind of address", () => {
  assert.deepEqual(seatOf("sd-sd-003"), { state: "SD", office: "upper", district: "003" });
  assert.deepEqual(seatOf("legislature-vt-upper-Addison-Rutland"), { state: "VT", office: "upper", district: "Addison-Rutland" });
  assert.deepEqual(seatOf("wa-hd-012-p1-special"), { state: "WA", office: "lower", district: "012" });
  assert.equal(seatOf("fl-special").office, "senate");
  assert.equal(seatOf("sd-al").office, "house");
});
test("names match in any order, without accents or punctuation", () => {
  assert.deepEqual(names({ q: "sanders bernie" }), [1]);
  assert.deepEqual(names({ q: "jose ramirez" }), [3]);
  assert.deepEqual(names({ q: "oneil" }), [4]);
  assert.deepEqual(names({ q: "sand" }).slice(-1), [5]);      // last names before first names
});
test("one wrong letter is forgiven only when nothing else matches", () => {
  assert.deepEqual(searchPeople(rows, { q: "bernie sandres" }), { rows: [rows[0]], close: true });
  assert.equal(searchPeople(rows, { q: "sanders" }).close, false);
  assert.ok(nearly("vanse", "vance") && nearly("vace", "vance") && !nearly("vince", "vanes"));
  assert.deepEqual(names({ q: "zzzz" }), []);
  assert.deepEqual(names({ q: "!!" }), []);
});
test("someone who holds a different office is not shown as holding the listed one", () => {
  assert.equal(standingLabel(1), "holds another office");
  assert.equal(standingLabel(7), "in office · won");
  assert.equal(standingLabel(2), "won");
  assert.equal(standingLabel(), "");
});
test("people in office come before others with the same name", () => {
  const smiths: Row[] = [[1, "Ann Smith", "mi", "REP", 0], [2, "Bo Smith", "wa-09", "DEM", 7]];
  assert.deepEqual(searchPeople(smiths, { q: "smith" }).rows.map((row) => row[0]), [2, 1]);
});
test("filters narrow and combine", () => {
  assert.deepEqual(names({ state: "MI" }).sort(), [4, 5]);
  assert.deepEqual(names({ state: "MI", party: "d" }), [5]);
  assert.deepEqual(names({ party: "other" }).sort(), [1, 6]);
  assert.deepEqual(names({ standing: "office", party: "r" }).sort(), [2, 4]);
  assert.deepEqual(names({ standing: "won" }).sort(), [2, 5]);
  assert.deepEqual(names({ office: "lower" }).sort(), [3, 4]);
});
test("a search survives a trip through the address, and nonsense is dropped", () => {
  const filters = { q: "o'neil & co", state: "MI", office: "lower", party: "r", standing: "" };
  assert.deepEqual(fromAddress(toAddress(filters)), filters);
  assert.deepEqual(fromAddress("?state=ZZ&party=toString&office=x"), { q: "", state: "", office: "", party: "", standing: "" });
});
test("a state legislature's seat can be asked for", () => {
  for (const text of ["Michigan House 77", "MI HD-77", "michigan state house district 77", "mi hd 077"])
    assert.equal(seatAsked(text, rows)[0]?.href, "/legislature/mi/#seat-lower-77", text);
  assert.equal(seatAsked("texas state house 77", rows)[0].title, "Texas State House District 77");
  assert.deepEqual(seatAsked("michigan house 999", rows), []);
  assert.deepEqual(seatAsked("michigan 77", rows), []);
  const known = { house: new Set(["mi-07"]), senate: new Set<string>() };
  assert.deepEqual(find("michigan house 7", known, null, [[8, "X Y", "mi-hd-007", "DEM", 0]]).map((hit) => hit.href), ["/race/mi-07", "/legislature/mi/#seat-lower-7"]);
});

test("every state seat the search offers is on its legislature's page", () => {
  const read = (file: string) => JSON.parse(readFileSync(new URL(`../public/${file}`, import.meta.url), "utf8"));
  const all: Row[] = read("data/search.json");
  const pages = new Map<string, Set<string>>();
  const missing = new Set<string>();
  for (const row of all) {
    const race = row[2], { state, office, district } = seatOf(race);
    if (office !== "upper" && office !== "lower") continue;
    const key = `${state}-${office}`;
    if (!pages.has(key)) {
      const members = read(`data/legislature/${state.toLowerCase()}.json`).chambers.find((c: { key: string }) => c.key === office).members;
      const drawn = read(`maps/sld/${state.toLowerCase()}-${office}.json`).features.map((f: { properties: object }) => f.properties);
      pages.set(key, new Set([...members, ...drawn].map((item: { district: string }) => seatAnchor(state, office, item.district))));
    }
    const hit = seatAsked(`${state} ${office === "upper" ? "sd" : "hd"} ${district}`, [row])[0];
    if (!hit || !pages.get(key)!.has(hit.href.split("#")[1])) missing.add(`${race} -> ${hit?.href}`);
  }
  assert.deepEqual([...missing], []);
});
