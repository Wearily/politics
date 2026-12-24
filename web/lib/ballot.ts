// Your ballot: which races a place votes in, and who is on the ballot in each.
// Pure functions first; only the saved list at the end touches the browser.
import type { Candidate, RaceSummary } from "./data";
import { districtKey } from "./find.ts";

type Listed = Pick<RaceSummary, "id" | "state" | "office" | "cycle">;
type Chambers = { chambers: { key: string; races?: { id: string; district: string }[] }[] };

const RANK: Record<string, number> = { president: 0, governor: 1, senate: 2, house: 3 };

// Statewide races, then the House seat, then the two seats in the state legislature.
export function ballotFor(house: string, races: Listed[], legislature: Chambers | null, districts: { upper: string | null; lower: string | null }): string[] {
  const state = house.split("-")[0].toUpperCase();
  const top = races
    .filter((race) => (race.cycle ?? 2026) === 2026)          // the election the ballot page is about
    .filter((race) => race.id === house || (race.state === state && race.office !== "house" && race.office !== "president"))
    .sort((x, y) => (RANK[x.office ?? "senate"] ?? 9) - (RANK[y.office ?? "senate"] ?? 9) || x.id.localeCompare(y.id))
    .map((race) => race.id);
  const local = (legislature?.chambers ?? []).flatMap((chamber) => {
    const mine = chamber.key === "upper" ? districts.upper : districts.lower;
    if (!mine) return [];
    // "1-p2" is the second of two elections held in district 1.
    return (chamber.races ?? []).filter((race) => districtKey(race.district.replace(/-p\d$/, "").replace(/, Position \d$/, "")) === districtKey(mine)).map((race) => race.id);
  });
  return [...top, ...local];
}

type Runner = Pick<Candidate, "ballots" | "withdrew" | "reached">;
// Who is on the ballot in the latest round: the general once it is set, everyone still running before that.
export function onBallot<T extends Runner>(candidates: T[]): { people: T[]; round: "general" | "general_runoff" | null } {
  for (const round of ["general_runoff", "general"] as const) {
    const people = candidates.filter((person) => person.ballots?.includes(`${round}:`));
    if (people.length) return { people, round };
  }
  return { people: candidates.filter((person) => !person.withdrew), round: null };
}
export const won = (person: Runner) => person.reached?.outcome === "won" && person.reached.stage.startsWith("general");

// The list is kept in the browser and nowhere else, and the address itself is not kept.
const STORE = "politics.ballot.v1";
export type SavedBallot = { races: string[]; exact: boolean };   // exact: placed by street address, not by ZIP code or city
export function loadBallot(): SavedBallot | null {
  try {
    const stored = JSON.parse(localStorage.getItem(STORE) ?? "null") as SavedBallot | null;
    return stored && Array.isArray(stored.races) && stored.races.length ? stored : null;
  } catch { return null; }
}
export function saveBallot(ballot: SavedBallot | null): void {
  try { if (ballot) localStorage.setItem(STORE, JSON.stringify(ballot)); else localStorage.removeItem(STORE); } catch { /* private mode */ }
}
