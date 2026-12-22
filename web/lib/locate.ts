// Placing an address. Only a street address leaves the device: it goes to the
// Census Bureau's address service, which answers with a point on the map, and
// the House district is worked out here from the Census's own lines.
import { at } from "./base";
import { shapeAt, zipIn } from "./find";
import type { Places } from "./find";
import { STATE_NAMES } from "./places";

export type Address = { x: number; y: number; state: string; matched: string; upper: string | null; lower: string | null };
type Layers = Record<string, { BASENAME?: string }[]>;
const layer = (all: Layers | undefined, word: string) => Object.entries(all ?? {}).find(([name]) => name.includes(word))?.[1]?.[0]?.BASENAME ?? null;

function locate(address: string): Promise<Address | null> {
  return new Promise((resolve) => {
    const name = `census${Date.now()}`;
    const script = document.createElement("script");
    const done = (value: Address | null) => { delete (window as never as Record<string, unknown>)[name]; script.remove(); resolve(value); };
    (window as never as Record<string, unknown>)[name] = (data: { result?: { addressMatches?: { matchedAddress: string; coordinates: { x: number; y: number }; addressComponents: { state: string }; geographies?: Layers }[] } }) => {
      const match = data.result?.addressMatches?.[0];
      done(match ? { x: match.coordinates.x, y: match.coordinates.y, state: match.addressComponents.state, matched: match.matchedAddress,
        upper: layer(match.geographies, "Legislative Districts - Upper"), lower: layer(match.geographies, "Legislative Districts - Lower") } : null);
    };
    script.onerror = () => done(null);
    script.src = `https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress?address=${encodeURIComponent(address)}&benchmark=Public_AR_Current&vintage=Current_Current&layers=54,56,58&format=jsonp&callback=${name}`;
    document.head.appendChild(script);
    setTimeout(() => done(null), 15000);
  });
}

// The House race for an address, falling back on the ZIP code's center when the street is not found.
export async function place(text: string, houseRaces: string[], places: Places | null): Promise<{ race: string | null; spot: Address | null; note: string }> {
  const spot = await locate(text);
  if (spot && STATE_NAMES[spot.state]) {
    const code = spot.state.toLowerCase();
    const seats = houseRaces.filter((id) => id.startsWith(`${code}-`));
    if (seats.length === 1) return { race: seats[0], spot, note: spot.matched };
    const shapes = await fetch(at(`/maps/lookup/${code}.json`)).then((r) => r.json()).catch(() => null);
    const race = shapes ? shapeAt(spot.x, spot.y, shapes.features) : null;
    if (race) return { race, spot, note: spot.matched };
  }
  const zip = zipIn(text);
  const race = (zip && places?.zips[zip]) || null;
  return { race, spot: null, note: race ? `Address not found; this is the center of ZIP ${zip}` : "" };
}
