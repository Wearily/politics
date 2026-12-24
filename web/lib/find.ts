// Turns what someone typed into places on the site. Pure functions, so they
// can be tested without a browser.
import { searchPeople, seatOf } from "./people.ts";
import type { Row } from "./people.ts";
import { districtKey, seatAnchor } from "./seats.ts";
export { districtKey };
import { NON_VOTING, STATE_NAMES, chamberName, districtName, stateDistrict } from "./places.ts";

export type Hit = { href: string; title: string; note?: string };
export type Places = { zips: Record<string, string>; cities: [string, string, string, number][] };
export type Known = { house: Set<string>; senate: Set<string>; president?: string | null; governor?: Set<string>; legislatures?: Set<string> };

const clean = (text: string) => text.toLowerCase().replace(/[.'’]/g, "").replace(/\s+/g, " ").trim();
const CODES = Object.keys(STATE_NAMES);
const BY_NAME = new Map(CODES.map((code) => [clean(STATE_NAMES[code]), code]));

// "mi-07" -> "Michigan 7th District"; "mi" -> "Michigan Senate";
// "mi-sd-021" -> "Michigan State Senate District 21"; "mi-hd-077" -> "Michigan State House District 77".
// A race after 2026 has its year at the end: "mi-07-2028" -> "Michigan 7th District 2028".
export function raceTitle(id: string): string {
  const later = /^(?!president|legislature)(.+)-(20\d\d)$/.exec(id);
  if (later) return `${raceTitle(later[1])} ${later[2]}`;
  const [state, seat, ...rest] = id.split("-");
  if ((seat === "sd" || seat === "hd") && rest.length) {
    const special = rest[rest.length - 1] === "special";
    const district = (special ? rest.slice(0, -1) : rest).join("-");
    return `${STATE_NAMES[state.toUpperCase()] ?? state.toUpperCase()} ${chamberName(state.toUpperCase(), seat === "sd" ? "state-senate" : "state-house")} District ${stateDistrict(district)}${special ? " (special)" : ""}`;
  }
  if (state === "president") return `President ${seat}`;
  if (state === "legislature" && rest.length > 1)
    return `${STATE_NAMES[seat.toUpperCase()]} ${chamberName(seat.toUpperCase(), rest[0] === "upper" ? "state-senate" : "state-house")} District ${rest.slice(1).join("-")}`;
  if (state === "legislature") return `${STATE_NAMES[seat.toUpperCase()] ?? seat.toUpperCase()} Legislature`;
  if (seat === "gov") return `${STATE_NAMES[state.toUpperCase()] ?? state.toUpperCase()} Governor`;
  const name = STATE_NAMES[state.toUpperCase()] ?? state.toUpperCase();
  if (!seat || seat === "special") return `${name} Senate${id.endsWith("-special") ? " (special)" : ""}`;
  if (NON_VOTING.has(state.toUpperCase())) return `${name} Delegate (non-voting)`;
  return `${name} ${districtName(seat === "al" ? "00" : seat)}`;
}

// A state, from its name, the start of its name, or its two letters.
export function statesMatching(text: string): string[] {
  const q = clean(text);
  if (!q) return [];
  if (q.length === 2 && STATE_NAMES[q.toUpperCase()]) return [q.toUpperCase()];
  return [...BY_NAME].filter(([name]) => name.startsWith(q)).map(([, code]) => code);
}

// "MI-7", "mi 07", "Michigan 7", "Michigan's 7th district", "texas at-large".
export function districtAsked(text: string): string | null {
  const q = clean(text).replace(/congressional|district|\bcd\b|\b(us |u s )?house\b/g, " ").replace(/\s+/g, " ").trim();
  const found = q.match(/^(.+?)[\s-]+(\d{1,2})(?:st|nd|rd|th)?$/) ?? q.match(/^(.+?)[\s-]+(at[\s-]?large|al)$/);
  if (!found) return null;
  const state = (found[1].length === 2 ? found[1].toUpperCase() : BY_NAME.get(found[1].replace(/s$/, ""))) ?? BY_NAME.get(found[1]);
  if (!state || !STATE_NAMES[state]) return null;
  const number = /^\d/.test(found[2]) ? found[2].padStart(2, "0") : "al";
  return `${state.toLowerCase()}-${number}`;
}

// "Michigan House 77", "MI SD-21": a seat in a state legislature, shown on its chamber's map.
// Only seats someone on file holds or ran for, so a made-up number finds nothing.
export function seatAsked(text: string, people: Row[]): Hit[] {
  const found = clean(text).replace(/-/g, " ").replace(/\b(district|dist|no|number)\b|#/g, " ").replace(/\s+/g, " ").trim()
    .match(/^(.+?)(?: state)? (senate|sen|sd|house|assembly|hd|ad|legislature|ld)(?: of (?:representatives|delegates))? (\S.*)$/);
  if (!found) return [];
  const state = BY_NAME.get(found[1]) ?? BY_NAME.get(found[1].replace(/s$/, "")) ?? (STATE_NAMES[found[1].toUpperCase()] ? found[1].toUpperCase() : null);
  if (!state) return [];
  const chamber = state === "NE" || /^(sen|sd)/.test(found[2]) ? "upper" : "lower";
  const place = (district: string) => seatAnchor(state, chamber, district);
  const wanted = place(found[3]);
  const hit = people.some((row) => { const seat = seatOf(row[2]); return seat.state === state && seat.office === chamber && place(seat.district) === wanted; });
  return hit ? [{ href: `/legislature/${state.toLowerCase()}/#${wanted}`, note: "who holds it, on the map",
    title: `${STATE_NAMES[state]} ${chamberName(state, chamber === "upper" ? "state-senate" : "state-house")} District ${/^\d/.test(found[3]) ? stateDistrict(found[3].replace(/\s/g, "")) : stateDistrict(found[3].replace(/\s/g, "-"))}` }] : [];
}

export const zipIn = (text: string): string | null => text.match(/(?:^|\D)(\d{5})(?:-\d{4})?\s*$/)?.[1] ?? null;
// A street address: a house number, then words.
export const looksLikeAddress = (text: string) => /^\s*\d+[a-z]?\s+\S+\s+\S+/i.test(text) && /[a-z]{3}/i.test(text);

export function cityHits(text: string, places: Places, limit = 5): Hit[] {
  const [first, ...rest] = text.split(",");
  const name = clean(first);
  if (name.length < 3) return [];
  const where = rest.length ? statesMatching(rest.join(" ")) : null;
  return places.cities
    .filter(([city, state]) => clean(city).startsWith(name) && (!where || where.includes(state)))
    .sort((x, y) => Number(clean(y[0]) === name) - Number(clean(x[0]) === name) || y[3] - x[3])
    .slice(0, limit)
    .map(([city, state, race]) => ({ href: `/race/${race}`, title: `${city}, ${state}`, note: `${raceTitle(race)} at the city’s center` }));
}

// What to offer while someone types a ZIP code or a city. Two places can share
// a name in one state; the larger is the one offered.
export function areaHits(text: string, places: Places, limit = 6): string[] {
  const q = text.trim();
  if (/^\d{3,5}$/.test(q)) {
    const found: string[] = [];
    for (const zip in places.zips) if (zip.startsWith(q) && zip !== q) found.push(zip);
    return found.sort().slice(0, limit);
  }
  return [...new Set(cityHits(q, places, limit * 2).map((hit) => hit.title))].slice(0, limit);
}

// The House race at the center of a ZIP code or city.
export function areaRace(text: string, places: Places): string | null {
  const zip = zipIn(text);
  if (zip) return places.zips[zip] ?? null;
  return cityHits(text, places, 1)[0]?.href.replace("/race/", "") ?? null;
}

// Everything that needs no lookup of an address.
export function find(text: string, known: Known, places: Places | null, people: Row[] | null, limit = 5): Hit[] {
  const q = text.trim();
  if (q.length < 2) return [];
  const hits: Hit[] = [];
  const district = districtAsked(q);
  if (district && known.house.has(district)) hits.push({ href: `/race/${district}`, title: raceTitle(district) });
  if (people) hits.push(...seatAsked(q, people));
  const zip = /^\d{5}(-\d{4})?$/.test(q) ? zipIn(q) : null;
  if (zip && places) {
    const race = places.zips[zip];
    if (race) hits.push({ href: `/race/${race}`, title: raceTitle(race), note: `at the center of ZIP ${zip}` });
  }
  if (known.president && /^(pres|white house|potus)/i.test(q)) hits.push({ href: `/race/${known.president}`, title: raceTitle(known.president) });
  if (!/\d/.test(q)) {
    for (const state of statesMatching(q).slice(0, 4)) {
      const code = state.toLowerCase();
      if (known.governor?.has(`${code}-gov`)) hits.push({ href: `/race/${code}-gov`, title: raceTitle(`${code}-gov`) });
      const seats = [...known.house].filter((id) => id.startsWith(`${code}-`));
      for (const id of [code, `${code}-special`]) if (known.senate.has(id)) hits.push({ href: `/race/${id}`, title: raceTitle(id) });
      if (seats.length === 1) hits.push({ href: `/race/${seats[0]}`, title: raceTitle(seats[0]) });
      if (known.legislatures?.has(code)) hits.push({ href: `/legislature/${code}`, title: raceTitle(`legislature-${code}`), note: "members and their votes" });
      if (seats.length > 1) hits.push({ href: `/house/${code}`, title: `${STATE_NAMES[state]} House districts`, note: `${seats.length} districts, with a map` });
    }
    if (places) hits.push(...cityHits(q, places));
    if (people && limit && q.length >= 3)
      hits.push(...searchPeople(people, { q }).rows.slice(0, limit).map(([id, person, race]) => ({ href: `/candidate/${id}`, title: person, note: raceTitle(race) })));
  }
  return hits.slice(0, 10);
}

// Is this point inside this shape? Shapes are GeoJSON polygons in longitude and latitude.
type Ring = number[][];
const inRing = (x: number, y: number, ring: Ring) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};
const inPolygon = (x: number, y: number, rings: Ring[]) => inRing(x, y, rings[0]) && !rings.slice(1).some((hole) => inRing(x, y, hole));
export function shapeAt(x: number, y: number, features: { geometry: { type: string; coordinates: unknown }; properties: { race: string } }[]): string | null {
  for (const feature of features) {
    const polygons = (feature.geometry.type === "Polygon" ? [feature.geometry.coordinates] : feature.geometry.coordinates) as Ring[][];
    if (polygons.some((rings) => inPolygon(x, y, rings))) return feature.properties.race;
  }
  return null;
}

// The people who sit for an address: everyone in the chamber whose district has the name the
// Census gave. Some districts elect more than one member, so this can be several people.
type Sitting = { id: number; name: string; district: string };
export function sittingFor(chambers: { key: string; name: string; members: Sitting[] }[], districts: { upper?: string | null; lower?: string | null }): Hit[] {
  const hits: Hit[] = [];
  for (const chamber of chambers) {
    const wanted = chamber.key === "upper" ? districts.upper : districts.lower;
    if (!wanted) continue;
    for (const member of chamber.members)
      if (districtKey(member.district) === districtKey(wanted))
        hits.push({ href: `/candidate/${member.id}`, title: member.name, note: `Your member of the state ${chamber.name} · District ${member.district}` });
  }
  return hits;
}
