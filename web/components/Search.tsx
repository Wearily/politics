"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { at } from "../lib/base";
import { find, looksLikeAddress, raceTitle, sittingFor } from "../lib/find";
import { ballotFor, saveBallot } from "../lib/ballot";
import type { SavedBallot } from "../lib/ballot";
import { place } from "../lib/locate";
import type { Hit, Places } from "../lib/find";

// One box for everything: a state, a district, a ZIP code, a city, a
// candidate, or a street address. Only a street address leaves the device: it
// goes to the Census Bureau's address service, which answers with a point on
// the map, and the district is worked out here from the Census's own lines.

const NONE: string[] = [];

export function Search({ races, senate, within, president = null, governor = NONE, statehouses = NONE }: { races: string[]; senate: string[]; within?: string; president?: string | null; governor?: string[]; statehouses?: string[] }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [places, setPlaces] = useState<Places | null>(null);
  const [people, setPeople] = useState<[number, string, string][] | null>(null);
  const [found, setFound] = useState<Hit[]>([]);
  const [ballot, setBallot] = useState<SavedBallot | null>(null);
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
    const { race, spot, note } = await place(text, races, places);
    if (!race) { setState("none"); return; }
    // Everything this address votes on: the House seat first, then statewide races, then who sits for it in the state capitol.
    const code = race.split("-")[0];
    const list: Hit[] = [{ href: `/race/${race}`, title: raceTitle(race), note }];
    for (const id of [...senate.filter((item) => item === code || item.startsWith(`${code}-`)), ...governor.filter((item) => item === `${code}-gov`)])
      list.push({ href: `/race/${id}`, title: raceTitle(id) });
    let file = null;
    if (spot && statehouses.includes(code) && (spot.upper || spot.lower)) {
      file = await fetch(at(`/data/legislature/${code}.json`)).then((r) => r.json()).catch(() => null);
      const sitting = file ? sittingFor(file.chambers, spot) : [];
      list.push(...sitting);
      if (file && sitting.length === 0) list.push({ href: `/legislature/${code}`, title: file.name, note: "Your state legislature" });
    }
    const listed = await fetch(at("/data/races.json")).then((r) => r.json()).catch(() => null);
    setBallot(listed ? { races: ballotFor(race, listed.races, file, { upper: spot?.upper ?? null, lower: spot?.lower ?? null }), exact: Boolean(spot) } : null);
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
      {found.length > 0 && ballot && <Link className="primary toballot" href="/ballot" onClick={() => saveBallot(ballot)}>See your whole ballot</Link>}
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
