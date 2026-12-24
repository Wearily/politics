// Finds people by name and narrows them by state, office, party and standing.
// Pure functions over public/data/search.json, so they can be tested alone.
import { STATE_NAMES } from "./places.ts";

// [person, name, the seat their page leads with, party code, 1 in office + 2 won + 4 the office held is that seat]
export type Row = [number, string, string, string?, number?];
export const IN_OFFICE = 1, WON = 2, HOLDS_IT = 4;

export const OFFICES = { president: "President", senate: "U.S. Senate", house: "U.S. House", governor: "Governor", upper: "State Senate", lower: "State House" } as const;
export const PARTIES = { d: "Democrat", r: "Republican", other: "Other" } as const;
export const STANDINGS = { office: "In office now", won: "Won their race" } as const;
export type OfficeKey = keyof typeof OFFICES;
export type PartyKey = keyof typeof PARTIES;
export type Filters = { q: string; state: string; office: string; party: string; standing: string };
export const NO_FILTERS: Filters = { q: "", state: "", office: "", party: "", standing: "" };

// "mi-hd-077" -> Michigan, State House; "legislature-mi-lower-77" likewise; "mi-07" -> U.S. House.
export function seatOf(id: string): { state: string; office: OfficeKey; district: string } {
  const [first, second, ...rest] = (id.startsWith("president") ? id : id.replace(/-20\d\d$/, "")).split("-");
  if (first === "president") return { state: "", office: "president", district: "" };
  if (first === "legislature") return { state: second.toUpperCase(), office: rest[0] === "upper" ? "upper" : "lower", district: rest.slice(1).join("-") };
  const state = first.toUpperCase();
  if (second === "gov") return { state, office: "governor", district: "" };
  if ((second === "sd" || second === "hd") && rest.length)
    return { state, office: second === "sd" ? "upper" : "lower", district: rest.join("-").replace(/-special$/, "").replace(/-p\d$/, "") };
  if (!second || second === "special") return { state, office: "senate", district: "" };
  return { state, office: "house", district: second };
}

export const partyKey = (code: string | null | undefined): PartyKey => (code === "DEM" || code === "DFL" ? "d" : code === "REP" ? "r" : "other");
const NAMES: Record<string, string> = { DEM: "Democrat", DFL: "Democrat", REP: "Republican", IND: "Independent", LIB: "Libertarian", GRE: "Green", NPA: "No party", NNE: "No party", CON: "Constitution", FWD: "Forward" };
export const partyLabel = (code: string | undefined) => (!code || code === "UNK" ? "Party not listed" : NAMES[code] ?? "Other party");

// "in office", or for someone listed by a race for a different seat, that they hold another.
export const standingLabel = (standing = 0) => [
  standing & HOLDS_IT ? "in office" : standing & IN_OFFICE ? "holds another office" : "", standing & WON ? "won" : "",
].filter(Boolean).join(" · ");

// Bare words: no accents, no periods, "O'Neil" and "ONeil" alike.
export const words = (text: string): string[] =>
  text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[.'’"“”]/g, "").split(/[^\p{L}\p{N}]+/u).filter(Boolean);
const SUFFIX = new Set(["jr", "sr", "ii", "iii", "iv"]);
const surname = (name: string[]) => name.filter((word) => !SUFFIX.has(word)).at(-1) ?? "";

// One letter added, dropped, changed, or two neighbors swapped.
export function nearly(typed: string, word: string): boolean {
  if (Math.abs(typed.length - word.length) > 1) return false;
  let i = 0;
  while (i < typed.length && typed[i] === word[i]) i++;
  const a = typed.slice(i), b = word.slice(i);
  return a.slice(1) === b.slice(1) || a === b.slice(1) || a.slice(1) === b
    || (a[0] === b[1] && a[1] === b[0] && a.slice(2) === b.slice(2));
}

// How well a name fits, or 0. Every typed word has to start a word of the name.
function fit(typed: string[], name: string[], loose: boolean): number {
  const starts = typed.every((part) => name.some((word) => word.startsWith(part) || (loose && part.length >= 4 && nearly(part, word))));
  if (!starts) return 0;
  const last = surname(name);
  if (typed.length === name.length && typed.every((part, index) => part === name[index])) return 5;
  if (typed.includes(last)) return 4;
  if (typed.some((part) => name.includes(part))) return 3;
  return typed.some((part) => last.startsWith(part)) ? 2 : 1;
}

const prepared = new WeakMap<Row[], { row: Row; name: string[]; seat: ReturnType<typeof seatOf> }[]>();
const prepare = (rows: Row[]) => {
  let ready = prepared.get(rows);
  if (!ready) prepared.set(rows, ready = rows.map((row) => ({ row, name: words(row[1]), seat: seatOf(row[2]) })));
  return ready;
};
const RANK = Object.keys(OFFICES);

// `close` is true when nothing matched as typed and these names are one letter off.
export function searchPeople(rows: Row[], filters: Partial<Filters>): { rows: Row[]; close: boolean } {
  const { q, state, office, party, standing } = { ...NO_FILTERS, ...filters };
  const typed = words(q);
  if (q.trim() && !typed.length) return { rows: [], close: false };
  const pool = prepare(rows).filter(({ row, seat }) =>
    (!state || seat.state === state) && (!office || seat.office === office) && (!party || partyKey(row[3]) === party)
    && (!standing || Boolean((row[4] ?? 0) & (standing === "won" ? WON : IN_OFFICE))));
  const pick = (loose: boolean) => pool.map((item) => ({ ...item, score: typed.length ? fit(typed, item.name, loose) : 1 })).filter((item) => item.score > 0);
  let found = pick(false);
  const close = found.length === 0 && typed.length > 0;
  if (close) found = pick(true);
  found.sort((x, y) => y.score - x.score
    // among equal fits, people who hold or won an office, then the biggest office
    || (typed.length ? Number(Boolean(y.row[4])) - Number(Boolean(x.row[4])) || RANK.indexOf(x.seat.office) - RANK.indexOf(y.seat.office) : 0)
    || surname(x.name).localeCompare(surname(y.name)) || x.row[1].localeCompare(y.row[1]));
  return { rows: found.map((item) => item.row), close: close && found.length > 0 };
}

// Filters in the page's address, so a search can be shared or returned to.
export function fromAddress(search: string): Filters {
  const given = new URLSearchParams(search);
  const one = (key: string, allowed: object) => { const value = given.get(key) ?? ""; return Object.hasOwn(allowed, value) ? value : ""; };
  return { q: (given.get("q") ?? "").slice(0, 100), state: one("state", STATE_NAMES), office: one("office", OFFICES), party: one("party", PARTIES), standing: one("standing", STANDINGS) };
}
export function toAddress(filters: Filters): string {
  const kept = Object.entries(filters).map(([key, value]) => [key, value.trim()]).filter(([, value]) => value);
  return kept.length ? `?${new URLSearchParams(kept)}` : "";
}
