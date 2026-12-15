"use client";

import Link from "next/link";
import { useState } from "react";
import { money, years } from "../lib/format";
import type { Candidate } from "../lib/data";
import { RaceMatches } from "./RaceMatches";

const FIRST = 6;     // candidates shown before "show all"

// In a state with party primaries the first choice a voter faces is inside
// one party, so the field can be narrowed to that primary. Where everyone
// runs in one primary there is nothing to narrow.
const GROUPS = [
  { id: "all", label: "Everyone", parties: null },
  { id: "dem", label: "Democratic primary", parties: ["DEM", "DFL"] },
  { id: "rep", label: "Republican primary", parties: ["REP"] },
  { id: "other", label: "Other parties and independents", parties: [] },
] as const;
const MAJOR = ["DEM", "DFL", "REP"];

function inGroup(person: Candidate, group: (typeof GROUPS)[number]): boolean {
  if (group.parties === null) return true;
  const party = person.party ?? "";
  return group.parties.length ? (group.parties as readonly string[]).includes(party) : !MAJOR.includes(party);
}

export function RaceField(props: { raceId: string; candidates: Candidate[]; byParty: boolean }) {
  const [chosen, setChosen] = useState("all");
  const groups = props.byParty ? GROUPS.filter((group) => props.candidates.some((person) => inGroup(person, group))) : [];
  const group = groups.find((item) => item.id === chosen) ?? GROUPS[0];
  const people = props.candidates.filter((person) => inGroup(person, group));
  const first = people.slice(0, FIRST), rest = people.slice(FIRST);
  return (
    <>
      {groups.length > 2 && (
        <div className="chips field" role="group" aria-label="Narrow the candidates">
          {groups.map((item) => (
            <button key={item.id} aria-pressed={item.id === group.id} onClick={() => setChosen(item.id)}>{item.label}</button>
          ))}
        </div>
      )}

      <RaceMatches raceId={props.raceId} only={group.parties === null ? null : people.map((person) => person.id)} />

      <h2 className="sub">{people.length} {people.length === 1 ? "candidate" : "candidates"}</h2>
      <ul className="cards">{first.map((person) => <Card key={person.id} person={person} />)}</ul>
      {rest.length > 0 && (
        <details className="more" key={group.id}>
          <summary>Show {rest.length} more</summary>
          <ul className="cards">{rest.map((person) => <Card key={person.id} person={person} />)}</ul>
        </details>
      )}
    </>
  );
}

const STAGE: Record<string, string> = { primary: "primary", primary_runoff: "primary runoff", general: "general election", general_runoff: "general runoff" };

// How the race ended for this person, from the last contest they were in.
function fate(person: Candidate): string | null {
  const reached = person.reached;
  if (!reached) return null;
  const share = reached.share === null ? "" : `, ${(reached.share * 100).toFixed(1)}%`;
  if (reached.outcome === "won") return `Won${share}`;
  if (reached.outcome === "advanced") return `Won the ${STAGE[reached.stage]}`;
  return `Lost the ${STAGE[reached.stage]}${share}`;
}

function Card({ person }: { person: Candidate }) {
  const initials = person.name.split(/\s+/).map((part) => part[0]).filter((c) => /[A-Z]/.test(c ?? "")).slice(0, 2).join("");
  const office = person.office;
  return (
    <li className="card">
      {person.photo
        ? <img className="face" src={`${person.photo}?width=160`} alt="" loading="lazy" width={64} height={64} />
        : <span className="face none" aria-hidden="true">{initials}</span>}
      <div>
        <h3><Link href={`/candidate/${person.id}`}>{person.name}</Link></h3>
        <p className="partyline">
          <span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.party_name}</span>
          {person.incumbent && <span className="tag">Incumbent</span>}
          {fate(person) && <span className="tag">{fate(person)}</span>}
        </p>
        <p className="soft small">
          {office ? `${office.title}, ${office.state}, ${years(office)}` : "Has not served in Congress"}
        </p>
        <p className="soft small">
          {person.votes_on_record > 0 ? `${person.votes_on_record.toLocaleString("en-US")} votes on record` : office ? "No votes loaded (served before 2013)" : "No voting record"}
          {" · "}Raised {money(person.raised)}
        </p>
        {person.photo && <p className="credit"><a href={person.photo}>Photo: Wikimedia Commons</a></p>}
      </div>
    </li>
  );
}
