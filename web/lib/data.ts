// Reads the files written by `python -m pipeline publish`. Used at build time
// only: every page is plain HTML by the time it is served.
import { readFileSync } from "node:fs";
import path from "node:path";

export type RaceSummary = {
  id: string; state: string; name: string; special: boolean; general: string | null;
  office?: Chamber; district?: string | null;
  held: boolean; has_results: boolean; candidates: number;
  winner?: { name: string; party: string | null; party_name: string } | null;
};
export type Chamber = "senate" | "house" | "president";
// A seat as a person's page refers to it.
export type RaceRef = {
  id: string; state: string; special: boolean; office?: Chamber; district?: string | null; cycle?: number;
  party?: string | null; party_name?: string; raised?: number | null; withdrew?: boolean;
  reached?: Candidate["reached"];
};
export type Candidate = {
  id: number; name: string; party: string | null; party_name: string; incumbent: boolean;
  photo: string | null; website: string | null; raised: number | null;
  ballots?: string[];
  withdrew?: boolean;
  status?: "declared" | "exploring" | "interested" | null;
  status_source?: string | null;
  role?: string | null;
  age?: number | null;
  money?: MoneySummary | null;
  reached?: { stage: string; party: string | null; votes: number | null; share: number | null; outcome: string | null } | null;
  office: { title: string; state: string; from: number; to: number | null } | null;
  votes_on_record: number;
};
export type Race = {
  positions_trial?: boolean;
  polls: Record<string, ContestPolls>;
  id: string; state: string; name: string; special: boolean;
  office?: Chamber; district?: string | null; cycle?: number;
  dates: { primary: string | null; primary_runoff: string | null; general: string | null; general_runoff: string | null };
  rules: { primary_type: string; primary_method: string; general_method: string; verified: boolean };
  held: boolean; results: null; candidates: Candidate[];
  issues?: import("./quiz").RaceIssue[];
};

export type Vote = {
  date: string; chamber: string; question: string; type: string; vote: "yea" | "nay"; broke_with_party: boolean;
  result: string | null; yeas: number | null; nays: number | null;
  split: Record<string, { yea: number; nay: number }> | null; source: string | null;
  plain?: { kind: "focused" | "package" | "not_policy"; does: string[]; also: string[]; partial?: boolean } | null;
  bill: string | null; title: string | null; summary: string | null; bill_source: string | null; area: string | null;
  amendment: { label: string | null; purpose: string | null; sponsor: string | null; own: boolean } | null;
};
export type Office = { title: string; state: string; from: number; to: number | null };
export type CandidateDetail = Pick<Candidate, "id" | "name" | "party" | "party_name" | "incumbent" | "photo" | "website" | "raised" | "reached" | "age"> & {
  money: MoneyDetail | null;
  race: RaceRef;
  races?: RaceRef[];
  offices: Office[];
  work?: string[]; role?: string | null;
  record: null | { votes: number; from: string; to: string; with_party: number | null; missed: number; breaks: Vote[]; recent: Vote[] };
  positions: unknown;
  stands: Stand[];
};
export type StandEvidence = {
  kind: "record" | "stated"; type: "vote" | "sponsorship" | "cosponsorship" | "passage"; value: number; date: string | null;
  title?: string | null; bill?: string | null; url?: string | null; vote?: "yea" | "nay" | null; quote?: string | null; reported?: boolean;
};
export type StandPosition = { value: number; confidence: number; count: number };
export type Stand = { axis: string; record?: StandPosition; stated?: StandPosition; evidence: StandEvidence[] };

const read = (file: string) => JSON.parse(readFileSync(path.join(process.cwd(), "public", "data", file), "utf8"));
export const races = (): RaceSummary[] => read("races.json").races;
export const race = (id: string): Race => read(`race/${id}.json`);
export const candidate = (id: string): CandidateDetail => read(`candidate/${id}.json`);

export { longDate, money, years } from "./format";
export { STATE_NAMES, districtName, seatName } from "./places";
import type { FeatureCollection } from "geojson";

// A map file written by tools/build_maps.py.
export const mapFile = (name: string): FeatureCollection =>
  JSON.parse(readFileSync(path.join(process.cwd(), "public", "maps", `${name}.json`), "utf8"));

export const senateRaces = () => races().filter((item) => (item.office ?? "senate") === "senate");
export const houseRaces = () => races().filter((item) => item.office === "house");
// The next presidential race, if one is published.
export const presidentRace = () => races().filter((item) => item.office === "president").sort((x, y) => x.id.localeCompare(y.id))[0] ?? null;


// Each state as one square, placed roughly where it sits: [column, row].
export const TILES: Record<string, [number, number]> = {
  AK: [0, 0], ME: [10, 0],
  VT: [9, 1], NH: [10, 1],
  WA: [0, 2], ID: [1, 2], MT: [2, 2], ND: [3, 2], MN: [4, 2], IL: [5, 2], WI: [6, 2], MI: [7, 2], NY: [8, 2], RI: [9, 2], MA: [10, 2],
  OR: [0, 3], NV: [1, 3], WY: [2, 3], SD: [3, 3], IA: [4, 3], IN: [5, 3], OH: [6, 3], PA: [7, 3], NJ: [8, 3], CT: [9, 3],
  CA: [0, 4], UT: [1, 4], CO: [2, 4], NE: [3, 4], MO: [4, 4], KY: [5, 4], WV: [6, 4], VA: [7, 4], MD: [8, 4], DE: [9, 4],
  AZ: [1, 5], NM: [2, 5], KS: [3, 5], AR: [4, 5], TN: [5, 5], NC: [6, 5], SC: [7, 5],
  OK: [3, 6], LA: [4, 6], MS: [5, 6], AL: [6, 6], GA: [7, 6],
  HI: [0, 7], TX: [3, 7], FL: [8, 7],
};


export type MoneySummary = {
  as_of: string | null; total: number; large_in_state_share: number | null; since?: number | null;
  sources: { small: number; large: number; committees: number; party: number; self: number; transfers: number; other: number; earlier: number };
};
export type MoneyDetail = {
  summary: MoneySummary | null;
  pac_groups: { category: string; label: string; amount: number; count: number }[];
  pac_givers: { name: string; org: string | null; label: string; amount: number }[];
  outside: { for: number; against: number; party_with_campaign: number;
             spenders: { name: string; label: string; supports: boolean; coordinated: boolean; amount: number }[] };
  employers: { name: string; amount: number; donors: number }[];
};

export type Poll = {
  pollster: string; partisan: "R" | "D" | null; sponsor: string | null; paid_by_a_side: boolean;
  start: string | null; end: string; sample: number | null; population: string | null; moe: number | null;
  undecided: number | null; url: string | null; values: Record<string, number>;
};
export type PollAverage = { polls: number; from: string; to: string; values: Record<string, number> };
export type ContestPolls = {
  held: string | null; candidates: { id: number; name: string }[]; polls: Poll[]; trackers: Poll[];
  average: PollAverage | null; average_independent: PollAverage | null;
  trend: { date: string; values: Record<string, number>; polls: number }[];
  result: Record<string, number>;
  miss: { winner: number; runner_up: number; polled_margin: number; actual_margin: number; difference: number } | null;
};
