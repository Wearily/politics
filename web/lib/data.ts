import type { Positions } from "./match";
// Reads the files written by `python -m pipeline publish`. Used at build time
// only: every page is plain HTML by the time it is served.
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

export type RaceSummary = {
  id: string; state: string; name: string; special: boolean; general: string | null;
  office?: Chamber; district?: string | null; nonvoting?: boolean;
  held: boolean; has_results: boolean; candidates: number;
  cycle?: number; holder?: Holder | null;
  winner?: { name: string; party: string | null; party_name: string } | null;
};
// Who holds a seat that is not up for a while, and what they have said about running again.
export type Holder = { id: number; name: string; party: string | null; plans: "running" | "undecided" | "retiring" | "term_limited" | null; source: string | null };
export type Chamber = "senate" | "house" | "president" | "governor" | "state-senate" | "state-house";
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
  status?: "declared" | "undecided" | "exploring" | "interested" | null;
  status_source?: string | null;
  role?: string | null;
  age?: number | null;
  money?: MoneySummary | null;
  reached?: { stage: string; party: string | null; votes: number | null; share: number | null; outcome: string | null } | null;
  office: Office | null;
  votes_on_record: number;
  positions?: Positions;
};
export type Race = {
  positions_trial?: boolean;
  polls: Record<string, ContestPolls>;
  id: string; state: string; name: string; special: boolean;
  office?: Chamber; district?: string | null; cycle?: number; nonvoting?: boolean;
  dates: { primary: string | null; primary_runoff: string | null; general: string | null; general_runoff: string | null };
  rules: { primary_type: string; primary_method: string; general_method: string; verified: boolean; check?: "agrees" | "differs" | null; check_basis?: string | null };
  holder?: Holder | null;
  seats?: number;            // how many are elected at once, where it is more than one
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
  changed?: { added: string[]; more: number; replaced: boolean; text: string };      // sections added after the summary was written
  others?: { date: string; chamber: string; type: string; bill: string; title: string | null; vote: "yea" | "nay"; yeas: number | null; nays: number | null; source: string | null }[];
  headline?: string; file?: string;      // the debate has been read: /data/votes/<file>.json
  spoke?: string;                        // where this person spoke in the debate
};
export type VoteReason = { point: string; quotes: { text: string; url: string; id: number | null; name: string; party: string; state: string }[] };
export type VoteReasons = { about: string; yes: VoteReason[]; no: VoteReason[]; debate: string[] };
export type Office = { title: string; state: string; from: number | null; to: number | null };
// A seat in a state legislature.
export type Seat = { state: string; chamber: "upper" | "lower"; chamber_name: string; district: string; party: string | null };
export type Member = {
  id: number; name: string; sort?: string | null; party: string | null; party_name: string; district: string; photo: string | null;
  votes: number; with_party: number | null;
  race?: string | null;      // the election for this seat, where the site has one
};
// The election for one district of a state legislature, as its legislature's file lists it.
export type SeatRace = {
  id: string; district: string; cycle: number; special: boolean; general: string | null; held: boolean; candidates: number;
  winner?: RaceSummary["winner"];
  winners?: NonNullable<RaceSummary["winner"]>[];      // in place of `winner`, where a district elects several
};
export type Legislature = {
  state: string; name: string; session: string | null; roll_calls: number; bills: number; complete?: boolean; from: string | null; to: string | null;
  chambers: { key: "upper" | "lower"; name: string; members: Member[]; races?: SeatRace[] }[];
};
export type LegislatureSummary = { state: string; name: string; members: number; roll_calls: number };
export type CandidateDetail = Pick<Candidate, "id" | "name" | "party" | "party_name" | "incumbent" | "photo" | "website" | "raised" | "reached" | "age"> & {
  money: MoneyDetail | null;
  race: RaceRef | null;
  races?: RaceRef[];
  next_up?: number | null;      // a member of Congress in no race here: the year the seat is next on the ballot
  seat?: Seat | null;
  desk?: Desk | null;
  sponsored?: { count: number; bills: { bill: string; title: string | null; date: string | null; url: string | null }[] } | null;
  offices: Office[];
  committees?: { name: string; url: string | null; role: string | null }[];
  work?: string[]; role?: string | null;
  record: null | { votes: number; from: string; to: string; with_party: number | null; missed: { share: number; typical: number } | null; explained?: Vote[]; breaks: Vote[]; recent: Vote[] };
  positions: unknown;
  stands: Stand[];
};
// What a governor did with the bills sent to them.
export type DeskBill = { bill: string; title: string | null; date: string; url: string | null; overridden?: boolean };
export type Desk = { signed: number; vetoed: number; overridden: number; from: string; to: string; newest: { vetoed: DeskBill[]; signed: DeskBill[] } };
export type StandEvidence = {
  kind: "record" | "stated"; type: "vote" | "sponsorship" | "cosponsorship" | "signature" | "veto" | "passage"; value: number; date: string | null;
  title?: string | null; bill?: string | null; url?: string | null; vote?: "yea" | "nay" | "kill" | "keep" | null; quote?: string | null; reported?: boolean; floor?: boolean;
};
export type StandPosition = { value: number; confidence: number; count: number };
export type Stand = { axis: string; record?: StandPosition; stated?: StandPosition; evidence: StandEvidence[] };

const read = (file: string) => JSON.parse(readFileSync(path.join(process.cwd(), "public", "data", file), "utf8"));
export const races = (): RaceSummary[] => read("races.json").races;
export const race = (id: string): Race => read(`race/${id}.json`);
export const candidate = (id: string): CandidateDetail => read(`candidate/${id}.json`);
export const peopleListed = (): string[] => (read("search.json") as [number][]).map(([id]) => String(id));
export const legislatures = (): LegislatureSummary[] => { try { return read("legislatures.json"); } catch { return []; } };
export const legislature = (state: string): Legislature => read(`legislature/${state.toLowerCase()}.json`);

export { initials, longDate, money, years } from "./format";
// Races for seats in state legislatures. They are listed with each legislature, not in races.json.
export const stateRaces = (): SeatRace[] =>
  legislatures().flatMap((item) => legislature(item.state).chambers.flatMap((chamber) => chamber.races ?? []));

export { NON_VOTING, STATE_CHAMBERS, STATE_NAMES, districtName, seatName, stateDistrict } from "./places";
import type { FeatureCollection } from "geojson";

// A map file written by tools/build_maps.py.
export const mapFile = (name: string): FeatureCollection =>
  JSON.parse(readFileSync(path.join(process.cwd(), "public", "maps", `${name}.json`), "utf8"));

// Election years with races on file. The first is the one whose addresses carry no year.
export const CYCLES = [2026, 2028];
export const cycleOf = (item: { cycle?: number }) => item.cycle ?? CYCLES[0];
const ofYear = (office: Chamber, cycle: number) => races().filter((item) => (item.office ?? "senate") === office && cycleOf(item) === cycle);
export const senateRaces = (cycle = CYCLES[0]) => ofYear("senate", cycle);
export const houseRaces = (cycle = CYCLES[0]) => ofYear("house", cycle);
export const governorRaces = (cycle = CYCLES[0]) => ofYear("governor", cycle);
const PLANS = { running: "running again", undecided: "has not said if they will run", retiring: "not running again", term_limited: "cannot run again" };
// One line about a race that has no winner yet: who holds the seat, or how many are in it.
export function seatLine(item: Pick<RaceSummary, "holder" | "candidates">): string {
  const count = `${item.candidates} ${item.candidates === 1 ? "candidate" : "candidates"}`;
  if (!item.holder) return count;
  const others = item.candidates - (item.holder.plans === "running" || item.holder.plans === "undecided" ? 1 : 0);
  return `${item.holder.name}, ${PLANS[item.holder.plans ?? "undecided"]}${others > 0 ? ` · ${others} ${others === 1 ? "other" : "others"} in the race` : ""}`;
}
// The next presidential race, if one is published.
export const presidentRace = () => races().filter((item) => item.office === "president").sort((x, y) => x.id.localeCompare(y.id))[0] ?? null;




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

// How many lines the latest count for a race had when the site was built, so
// the page can leave room for it while the live one loads.
export function resultLines(id: string): number {
  const file = path.join(process.cwd(), "public", "data", "results", `${id}.json`);
  if (!existsSync(file)) return 0;
  const { contests } = JSON.parse(readFileSync(file, "utf8")) as { contests?: { candidates: unknown[] }[] };
  return contests?.at(-1)?.candidates.length ?? 0;
}
