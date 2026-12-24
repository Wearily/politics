import { test } from "node:test";
import assert from "node:assert/strict";
import { seatName, noVotes, photoCredit } from "./places.ts";
import { areaHits, areaRace, districtKey, sittingFor, cityHits, districtAsked, find, looksLikeAddress, raceTitle, shapeAt, statesMatching, zipIn } from "./find.ts";
import { stateDistrict } from "./places.ts";

const known = { house: new Set(["mi-07", "mi-08", "wy-al"]), senate: new Set(["mi", "fl-special"]) };
const places = { zips: { "48823": "mi-07" }, cities: [["Lansing", "MI", "mi-07", 100], ["Lansing", "KS", "ks-02", 30], ["Lansingburgh", "NY", "ny-20", 5]] as [string, string, string, number][] };

test("a district can be asked for in many ways", () => {
  for (const text of ["MI-7", "mi 07", "Michigan 7", "Michigan's 7th district", "michigan 7th"]) assert.equal(districtAsked(text), "mi-07", text);
  assert.equal(districtAsked("Wyoming at-large"), "wy-al");
  assert.equal(districtAsked("Lansing"), null);
});

test("states, ZIP codes and addresses are told apart", () => {
  assert.deepEqual(statesMatching("mich"), ["MI"]);
  assert.deepEqual(statesMatching("WY"), ["WY"]);
  assert.equal(zipIn("123 Main St, Lansing MI 48823"), "48823");
  assert.equal(looksLikeAddress("123 Main St, Lansing MI"), true);
  assert.equal(looksLikeAddress("48823"), false);
  assert.equal(looksLikeAddress("Michigan 7"), false);
});

test("titles", () => {
  assert.equal(raceTitle("mi-07"), "Michigan 7th District");
  assert.equal(raceTitle("wy-al"), "Wyoming At-large");
  assert.equal(raceTitle("fl-special"), "Florida Senate (special)");
});

test("find puts the pieces together", () => {
  assert.equal(find("48823", known, places, null)[0].href, "/race/mi-07");
  assert.deepEqual(find("Michigan", known, places, null).map((hit) => hit.href), ["/race/mi", "/house/mi"]);
  assert.equal(find("Wyoming", known, places, null)[0].href, "/race/wy-al");      // one seat: straight to the race
  assert.equal(cityHits("lansing, ks", places)[0].href, "/race/ks-02");
  assert.equal(cityHits("lansing", places)[0].title, "Lansing, MI");
  assert.equal(find("Pat Ex", known, places, [[9, "Pat Example", "mi-07"]])[0].href, "/candidate/9");
});

test("a point is placed in the right shape, holes respected", () => {
  const square = (x: number, y: number, size: number) => [[x, y], [x, y + size], [x + size, y + size], [x + size, y], [x, y]];
  const features = [
    { geometry: { type: "Polygon", coordinates: [square(0, 0, 10), square(4, 4, 2)] }, properties: { race: "a" } },
    { geometry: { type: "MultiPolygon", coordinates: [[square(4, 4, 2)], [square(20, 20, 1)]] }, properties: { race: "b" } },
  ];
  assert.equal(shapeAt(1, 1, features), "a");
  assert.equal(shapeAt(5, 5, features), "b");
  assert.equal(shapeAt(20.5, 20.5, features), "b");
  assert.equal(shapeAt(50, 50, features), null);
});

test("governor races have their own names and come up for a state", () => {
  assert.equal(raceTitle("tx-gov"), "Texas Governor");
  const hits = find("texas", { house: new Set(), senate: new Set(), governor: new Set(["tx-gov"]) }, null, null);
  assert.deepEqual(hits.map((hit) => hit.href), ["/race/tx-gov"]);
});

test("a delegate's race is named as one", () => {
  assert.equal(raceTitle("gu-al"), "Guam Delegate (non-voting)");
  assert.equal(raceTitle("wy-al"), "Wyoming At-large");
});

test("district names match across spellings, and shared districts list everyone", () => {
  assert.equal(districtKey("First Suffolk"), districtKey("1st Suffolk"));
  assert.equal(districtKey("05"), districtKey("5"));
  assert.notEqual(districtKey("30A"), districtKey("30B"));
  const chambers = [
    { key: "upper", name: "Senate", members: [{ id: 1, name: "A", district: "21" }, { id: 2, name: "B", district: "2" }] },
    { key: "lower", name: "House", members: [{ id: 3, name: "C", district: "77" }, { id: 4, name: "D", district: "77" }, { id: 5, name: "E", district: "7" }] },
  ];
  const hits = sittingFor(chambers, { upper: "21", lower: "077" });
  assert.deepEqual(hits.map((hit) => hit.href), ["/candidate/1", "/candidate/3", "/candidate/4"]);
  assert.match(hits[0].note!, /member of the state Senate · District 21/);
});

test("a state legislature's district race is named by chamber and district", () => {
  assert.equal(raceTitle("mi-sd-021"), "Michigan State Senate District 21");
  assert.equal(raceTitle("mi-hd-077"), "Michigan State House District 77");
  assert.equal(raceTitle("mi-hd-110"), "Michigan State House District 110");
  assert.equal(raceTitle("sd-sd-003"), "South Dakota State Senate District 3");
  assert.equal(raceTitle("mi-sd-035-special"), "Michigan State Senate District 35 (special)");
  assert.equal(raceTitle("ma-hd-1st-suffolk"), "Massachusetts State House District 1st Suffolk");
  // the seats it must not be confused with
  assert.equal(raceTitle("sd-al"), "South Dakota At-large");
  assert.equal(raceTitle("mi-07"), "Michigan 7th District");
  assert.equal(raceTitle("mi"), "Michigan Senate");
  assert.equal(seatName({ state: "MI", office: "state-senate", district: "021" }), "Michigan State Senate District 21");
  assert.equal(seatName({ state: "MI", office: "state-house", district: "077" }), "Michigan State House District 77");
  assert.equal(seatName({ state: "MI", office: "house", district: "07" }), "Michigan 7th District");
  assert.equal(seatName({ state: "MI" }), "Michigan Senate");
  assert.equal(seatName({ state: "MI", office: "state-senate", district: "021" }), raceTitle("mi-sd-021"));
});

test("state districts are written the way the legislature writes them", () => {
  assert.equal(stateDistrict("007"), "7");
  assert.equal(stateDistrict("001a"), "1A");
  assert.equal(stateDistrict("first-essex"), "First Essex");
});

test("a district with separate positions says which", () => {
  assert.equal(stateDistrict("001-p2"), "1, Position 2");
  assert.equal(raceTitle("wa-hd-012-p1"), "Washington State House District 12, Position 1");
});

test("Nebraska has a Legislature, not a State Senate", () => {
  assert.equal(raceTitle("ne-sd-002"), "Nebraska Legislature District 2");
});

test("someone with no votes on file is told apart by office", () => {
  assert.equal(noVotes({ title: "State Representative", to: null }), "Votes in the legislature not loaded yet");
  assert.equal(noVotes({ title: "U.S. Representative", to: 2011 }), "No votes loaded (served before 2013)");
  assert.equal(noVotes({ title: "Governor", to: null }), "No voting record");
  assert.equal(noVotes(null), "No voting record");
});

test("a photo is credited to the site it comes from", () => {
  assert.equal(photoCredit("https://commons.wikimedia.org/x.jpg"), "Wikimedia Commons");
  assert.equal(photoCredit("http://www.capitol.tn.gov/a/b.jpg"), "capitol.tn.gov");
});

test("links reach a page's own address, and map names hold what is drawn on them", async () => {
  const { page } = await import("./base.ts");
  const { spoken } = await import("./places.ts");
  assert.deepEqual(["/", "/races", "/quiz?race=tx", "/how/#match", "/races#top", "#you"].map(page),
    ["/", "/races/", "/quiz/?race=tx", "/how/#match", "/races/#top", "#you"]);
  assert.equal(spoken("Alaska: 1 district", "AK"), "Alaska, AK: 1 district");
  assert.equal(spoken("Texas 7th District: won by A. Person", "7"), "Texas District 7: won by A. Person");
});

test("a ZIP code or city is offered while it is typed, and finds its race", () => {
  assert.deepEqual(areaHits("488", places), ["48823"]);
  assert.deepEqual(areaHits("48823", places), []);                 // nothing left to finish
  assert.deepEqual(areaHits("la", places), []);
  assert.deepEqual(areaHits("lansing", places), ["Lansing, MI", "Lansing, KS", "Lansingburgh, NY"]);
  assert.equal(areaRace("48823-1234", places), "mi-07");
  assert.equal(areaRace("Lansing, KS", places), "ks-02");
  assert.equal(areaRace("00000", places), null);
});

test("a later race's address carries its year into its title and its seat", async () => {
  const { seatOf } = await import("./people.ts");
  assert.equal(raceTitle("mi-07-2028"), "Michigan 7th District 2028");
  assert.equal(raceTitle("nh-gov-2028"), "New Hampshire Governor 2028");
  assert.equal(raceTitle("president-2028"), "President 2028");
  assert.deepEqual(seatOf("mi-2028"), { state: "MI", office: "senate", district: "" });
  assert.deepEqual(seatOf("mi-07-2028"), { state: "MI", office: "house", district: "07" });
});
