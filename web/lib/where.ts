// From where someone votes to the races they vote in. Only a street address
// leaves the device (see locate.ts); a ZIP code or city is looked up here.
import { at } from "./base";
import { ballotFor } from "./ballot";
import type { SavedBallot } from "./ballot";
import type { RaceSummary } from "./data";
import { areaRace, looksLikeAddress } from "./find";
import { place } from "./locate";
import { loadPlaces } from "./searchdata";

const json = (path: string) => fetch(at(path)).then((r) => { if (!r.ok) throw new Error(path); return r.json(); });

export async function whereYouVote(street: string, area: string): Promise<SavedBallot | null> {
  const [{ races }, places] = await Promise.all([json("/data/races.json") as Promise<{ races: RaceSummary[] }>, loadPlaces()]);
  const house = races.filter((race) => race.office === "house").map((race) => race.id);
  const found = looksLikeAddress(street) ? await place([street, area].filter(Boolean).join(", "), house, places) : null;
  const race = found?.race ?? areaRace(area || street, places);
  if (!race) return null;
  const spot = found?.spot ?? null;
  const legislature = spot?.upper || spot?.lower ? await json(`/data/legislature/${race.split("-")[0]}.json`).catch(() => null) : null;
  return { races: ballotFor(race, races, legislature, { upper: spot?.upper ?? null, lower: spot?.lower ?? null }), exact: Boolean(spot) };
}
