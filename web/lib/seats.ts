// Matches the people and elections of a state legislature to the districts on
// its map. Sources spell a district's name differently ("Norfolk, Plymouth and
// Bristol", "Norfolk-Plymouth-Bristol"), so names are compared bare.

// A district's name as two sources write it: "05" and "5", "First Suffolk" and "1st Suffolk".
const ORDINALS: Record<string, string> = { first: "1st", second: "2nd", third: "3rd", fourth: "4th", fifth: "5th", sixth: "6th", seventh: "7th", eighth: "8th", ninth: "9th", tenth: "10th" };
export function districtKey(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim().split(" ")
    .map((word) => ORDINALS[word] ?? word.replace(/^0+(?=\d)/, "")).join(" ");
}

const bare = (district: string) => districtKey(district).replace(/\band\b|[^a-z0-9]/g, "");
// An Idaho House district elects two people to seats A and B, over the same ground.
const drawnAs = (state: string, chamber: string, district: string) =>
  bare(state === "ID" && chamber === "lower" ? district.replace(/[AB]$/i, "") : district);

export const seatAnchor = (state: string, chamber: string, district: string) => `seat-${chamber}-${drawnAs(state, chamber, district)}`;

type Placed = { district: string };
export type SeatGroup<M, R> = { anchor: string; district: string; members: M[]; races: R[] };

// `drawn`: the names on the map. Returns one group for each, and the names of
// districts the map does not have (some overlap others; tribal seats have no lines).
export function seatGroups<M extends Placed, R extends Placed>(state: string, chamber: string, drawn: string[], members: M[], races: R[]):
  { groups: SeatGroup<M, R>[]; undrawn: string[] } {
  const groups = new Map(drawn.map((district) => {
    const anchor = seatAnchor(state, chamber, district);
    return [anchor, { anchor, district, members: [] as M[], races: [] as R[] }];
  }));
  const undrawn = new Set<string>();
  const put = <T extends Placed>(item: T, into: "members" | "races") => {
    const group = groups.get(seatAnchor(state, chamber, item.district));
    if (group) (group[into] as unknown as T[]).push(item); else undrawn.add(item.district);
  };
  members.forEach((member) => put(member, "members"));
  races.forEach((race) => put(race, "races"));
  // The spelling used in the rest of the page wins over the map's.
  for (const group of groups.values()) {
    const [first] = group.members;
    if (first && state !== "ID") group.district = first.district;
  }
  return { groups: [...groups.values()], undrawn: [...undrawn] };
}
