"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { at } from "../lib/base";
import { find, looksLikeAddress, raceTitle, shapeAt, sittingFor, zipIn } from "../lib/find";
import type { Hit, Places } from "../lib/find";
import { STATE_NAMES } from "../lib/places";

// One box for everything: a state, a district, a ZIP code, a city, a
// candidate, or a street address. Only a street address leaves the device: it
// goes to the Census Bureau's address service, which answers with a point on
// the map, and the district is worked out here from the Census's own lines.

type Address = { x: number; y: number; state: string; matched: string; upper: string | null; lower: string | null };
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

const NONE: string[] = [];

export function Search({ races, senate, within, president = null, governor = NONE, statehouses = NONE }: { races: string[]; senate: string[]; within?: string; president?: string | null; governor?: string[]; statehouses?: string[] }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [places, setPlaces] = useState<Places | null>(null);
  const [people, setPeople] = useState<[number, string, string][] | null>(null);
  const [found, setFound] = useState<Hit[]>([]);
  const [state, setState] = useState<"idle" | "looking" | "none">("idle");
  const asked = useRef(false);
  const known = useMemo(() => ({ house: new Set(races), senate: new Set(senate), president, governor: new Set(governor), legislatures: new Set(statehouses) }), [races, senate, president, governor, statehouses]);

  const load = () => {
    if (asked.current) return;
    asked.current = true;
    fetch(at("/maps/places.json")).then((r) => r.json()).then(setPlaces).catch(() => {});
    fetch(at("/data/search.json")).then((r) => r.json()).then(setPeople).catch(() => {});
  };

  const address = looksLikeAddress(text);
  const hits = useMemo(() => {
    const all = find(text, known, places, people);
    return within ? all.filter((hit) => hit.href.includes(`/${within.toLowerCase()}`) || hit.href.startsWith("/candidate")) : all;
  }, [text, known, places, people, within]);

  async function lookUp() {
    setState("looking");
    setFound([]);
    const spot = await locate(text);
    let race: string | null = null;
    let note = "";
    if (spot && STATE_NAMES[spot.state]) {
      const code = spot.state.toLowerCase();
      const seats = races.filter((id) => id.startsWith(`${code}-`));
      if (seats.length === 1) race = seats[0];
      else {
        const shapes = await fetch(at(`/maps/lookup/${code}.json`)).then((r) => r.json()).catch(() => null);
        race = shapes ? shapeAt(spot.x, spot.y, shapes.features) : null;
      }
      note = spot.matched;
    }
    if (!race) {           // no match for the street: fall back on the ZIP code, and say so
      const zip = zipIn(text);
      race = (zip && places?.zips[zip]) || null;
      note = race ? `Address not found; this is the center of ZIP ${zip}` : "";
    }
    if (!race) { setState("none"); return; }
    // Everything this address votes on: the House seat first, then statewide races, then who sits for it in the state capitol.
    const code = race.split("-")[0];
    const list: Hit[] = [{ href: `/race/${race}`, title: raceTitle(race), note }];
    for (const id of [...senate.filter((item) => item === code || item.startsWith(`${code}-`)), ...governor.filter((item) => item === `${code}-gov`)])
      list.push({ href: `/race/${id}`, title: raceTitle(id) });
    if (spot && statehouses.includes(code) && (spot.upper || spot.lower)) {
      const file = await fetch(at(`/data/legislature/${code}.json`)).then((r) => r.json()).catch(() => null);
      const sitting = file ? sittingFor(file.chambers, spot) : [];
      list.push(...sitting);
      if (file && sitting.length === 0) list.push({ href: `/legislature/${code}`, title: file.name, note: "Your state legislature" });
    }
    setFound(list);
    setState("idle");
  }

  return (
    <form className="search" role="search" onSubmit={(event) => {
      event.preventDefault();
      if (address) lookUp(); else if (hits[0]) router.push(hits[0].href);
    }}>
      <label htmlFor="find" className="soft small">Find your race</label>
      <div className="searchrow">
        <input id="find" type="search" value={text} autoComplete="off" placeholder="Address, ZIP, city, state or name"
               onFocus={load} onChange={(event) => { setText(event.target.value); setFound([]); setState("idle"); load(); }} />
        {address && <button type="submit" className="primary">{state === "looking" ? "Looking…" : "Find"}</button>}
      </div>
      <ul className="hits" aria-live="polite">
        {found.map((hit) => <Row key={hit.href} hit={hit} />)}
        {!address && hits.map((hit) => <Row key={hit.href + hit.title} hit={hit} />)}
      </ul>
      {state === "none" && <p className="soft small">No match for that address. Try adding the city, state and ZIP code.</p>}
      {address && found.length === 0 && state === "idle" && <p className="soft small">A street address is sent to the Census Bureau’s address service to place it.</p>}
      {!address && text.trim().length >= 3 && hits.length === 0 && places && <p className="soft small">Nothing found.</p>}
    </form>
  );
}

function Row({ hit }: { hit: Hit }) {
  return (
    <li>
      <Link href={hit.href}>
        <span className="racename">{hit.title}</span>
        {hit.note && <span className="soft small">{hit.note}</span>}
      </Link>
    </li>
  );
}
