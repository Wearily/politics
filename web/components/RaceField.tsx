"use client";

import Link from "./Go";
import { Face } from "./Face";
import { useState } from "react";
import type { KeyboardEvent } from "react";
import { Info } from "lucide-react";
import { money, years } from "../lib/format";
import type { Candidate, ContestPolls } from "../lib/data";
import { noVotes, photoCredit } from "../lib/places";
import { Polls } from "./Polls";
import { RaceIssues } from "./RaceIssues";
import { MatchIntro, MatchLine, useRaceMatch } from "./RaceMatches";
import type { RaceMatch } from "./RaceMatches";
import { RaceResults } from "./RaceResults";

const FIRST = 6;     // candidates shown before "show all"

// A race is a series of contests, and the field is different in each: a
// party's primary, a runoff, the general. When the ballots are known the
// page can be narrowed to any one of them; before that, to a party.
type Group = { id: string; label: string; has: (person: Candidate) => boolean };
const MAJOR = ["DEM", "DFL", "REP"];
const PARTY: Record<string, string> = { DEM: "Democratic ", REP: "Republican ", "": "" };
const STAGES = ["general_runoff", "general", "primary_runoff", "primary"];
const STAGE_LABEL: Record<string, string> = { primary: "primary", primary_runoff: "primary runoff", general: "General election", general_runoff: "General runoff" };
const TABS = [{ id: "results", label: "Results" }, { id: "polls", label: "Polls" }, { id: "issues", label: "Issues" }, { id: "people", label: "Candidates" }];
const EVERYONE: Group = { id: "all", label: "Everyone", has: () => true };

function groupsFor(candidates: Candidate[], byParty: boolean): Group[] {
  const contests = [...new Set(candidates.flatMap((person) => person.ballots ?? []))];
  if (contests.length > 0) {
    contests.sort((x, y) => STAGES.indexOf(x.split(":")[0]) - STAGES.indexOf(y.split(":")[0]) || x.localeCompare(y));
    const dropped: Group[] = candidates.some((person) => person.withdrew)
      ? [{ id: "dropped", label: "Dropped out", has: (person: Candidate) => Boolean(person.withdrew) }] : [];
    return [EVERYONE, ...dropped, ...contests.map((contest) => {
      const [stage, party] = contest.split(":");
      const words = `${PARTY[party] ?? `${party} `}${STAGE_LABEL[stage]}`;
      return { id: contest, label: words.charAt(0).toUpperCase() + words.slice(1), has: (person: Candidate) => (person.ballots ?? []).includes(contest) };
    })].sort((x, y) => Number(x.id === "dropped") - Number(y.id === "dropped"));
  }
  if (!byParty) return [];
  // Before any ballot exists, a presidential field is narrowed by party, not by a primary that has no date.
  const early = candidates.some((person) => person.status);
  const of = (parties: string[]) => (person: Candidate) => parties.includes(person.party ?? "");
  return [
    EVERYONE,
    { id: "dem", label: early ? "Democratic" : "Democratic primary", has: of(["DEM", "DFL"]) },
    { id: "rep", label: early ? "Republican" : "Republican primary", has: of(["REP"]) },
    { id: "other", label: "Other parties and independents", has: (person: Candidate) => !MAJOR.includes(person.party ?? "") },
  ].filter((group) => candidates.some(group.has));
}

export function RaceField(props: { raceId: string; candidates: Candidate[]; byParty: boolean; polls: Record<string, ContestPolls>; lines: number }) {
  const groups = groupsFor(props.candidates, props.byParty);
  // Open on the latest round: the general election (or its runoff) once that ballot is known,
  // and everyone while the race is still in its primaries.
  const latest = groups.find((item) => item.id.startsWith("general_runoff:")) ?? groups.find((item) => item.id.startsWith("general:"));
  const [chosen, setChosen] = useState(latest?.id ?? "all");
  // A race still years off has nothing to count and no polls: it is its people and where they stand.
  const counted = props.lines > 0, polled = Object.keys(props.polls).length > 0;
  const tabs = TABS.filter((item) => (item.id !== "results" || counted) && (item.id !== "polls" || polled));
  const [tab, setTab] = useState(tabs[0].id);
  const group = groups.find((item) => item.id === chosen) ?? EVERYONE;
  const matched = useRaceMatch(props.raceId, props.candidates.some((person) => Object.keys(person.positions ?? {}).length > 0));
  // With quiz answers saved, the people closest to you come first; otherwise the order the race file gives.
  const rank = new Map(matched.kind === "matches" ? matched.rows.map((row, index) => [row.person.id, row.result.score === null ? 9999 : index]) : []);
  const people = props.candidates.filter(group.has)
    .map((person, index) => ({ person, index }))
    .sort((x, y) => (rank.get(x.person.id) ?? 9999) - (rank.get(y.person.id) ?? 9999) || x.index - y.index)
    .map(({ person }) => person);
  const comparable = people.filter((person) => Object.keys(person.positions ?? {}).length > 0);
  const early = props.candidates.some((person) => person.status);
  const first = people.slice(0, FIRST), rest = people.slice(FIRST);
  // Arrow keys move along the tabs, as they do in any set of tabs.
  const onTabKey = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    const here = tabs.findIndex((item) => item.id === tab);
    const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : step ? (here + step + tabs.length) % tabs.length : null;
    if (next === null) return;
    event.preventDefault();
    setTab(tabs[next].id);
    document.getElementById(`tab-${tabs[next].id}`)?.focus();
  };
  return (
    <>
      {groups.length > 2 && (
        <div className="chips field" role="group" aria-label="Narrow the candidates">
          {groups.map((item) => (
            <button key={item.id} aria-pressed={item.id === group.id} onClick={() => setChosen(item.id)}>{item.label}</button>
          ))}
        </div>
      )}

      {/* On a phone one panel shows at a time; on a wide screen they sit side by side. */}
      <div className="tabs" role="tablist" aria-label="Sections">
        {tabs.map((item) => (
          <button key={item.id} id={`tab-${item.id}`} role="tab" aria-selected={tab === item.id} aria-controls={`panel-${item.id}`}
                  tabIndex={tab === item.id ? 0 : -1} onKeyDown={onTabKey} onClick={() => setTab(item.id)}>{item.label}</button>
        ))}
      </div>
      <div className={counted ? "racegrid" : "racegrid uncounted"} data-tab={tab}>
        {counted && <div className="panel p-results" id="panel-results" role="tabpanel" aria-labelledby="tab-results">
          <RaceResults rows={props.lines} raceId={props.raceId} focus={group.id.includes(":") ? group.id : null} />
        </div>}
        {polled && <div className="panel p-polls" id="panel-polls" role="tabpanel" aria-labelledby="tab-polls">
          <Polls data={props.polls[group.id.includes(":") ? group.id : "general:"] ?? null} />
        </div>}
        <div className="panel p-issues" id="panel-issues" role="tabpanel" aria-labelledby="tab-issues">
          <RaceIssues raceId={props.raceId} only={group.id === "all" ? null : people.map((person) => person.id)} />
        </div>
        <div className="panel p-people" id="panel-people" role="tabpanel" aria-labelledby="tab-people">
          <h2 className="sub">{people.length === 0 ? "No one has announced yet" : `${people.length} ${people.length === 1 ? "candidate" : "candidates"}`}</h2>
          {people.length > 0 && <MatchIntro state={matched} raceId={props.raceId} />}
          {comparable.length > 1 && <p className="small"><Link href={`/compare?race=${props.raceId}&who=${comparable.slice(0, 2).map((person) => person.id).join(",")}`}>Compare candidates side by side</Link></p>}
          <ul className="cards">{first.map((person) => <Card key={person.id} person={person} early={early} matched={matched} />)}</ul>
          {rest.length > 0 && (
            <details className="more" key={group.id}>
              <summary>Show {rest.length} more</summary>
              <ul className="cards">{rest.map((person) => <Card key={person.id} person={person} early={early} matched={matched} />)}</ul>
            </details>
          )}
        </div>
      </div>
    </>
  );
}

const STAGE: Record<string, string> = { primary: "primary", primary_runoff: "primary runoff", general: "general election", general_runoff: "general runoff" };

// How the race ended for this person, from the last contest they were in.
const STATUS: Record<string, string> = { declared: "Declared", undecided: "Has not said if they will run", exploring: "Exploring a run", interested: "Says they may run" };

// Someone who quit after ballots were printed still shows up in the count.
function stayed(person: Candidate): string | null {
  return person.withdrew && person.reached ? `Quit the race but was still on the ${STAGE[person.reached.stage]} ballot, so votes for them were counted.` : null;
}

function fate(person: Candidate, early = false): string | null {
  const reached = person.reached;
  if (early && !person.status && !reached && !person.withdrew) return "Registered with the FEC";
  if (person.status && !reached && !person.withdrew) return STATUS[person.status];
  if (person.withdrew) return "Dropped out";
  if (!reached) return null;
  const share = reached.share === null ? "" : `, ${(reached.share * 100).toFixed(1)}%`;
  if (reached.outcome === "won") return `Won${share}`;
  if (reached.outcome === "advanced") return `Won the ${STAGE[reached.stage]}`;
  return `Lost the ${STAGE[reached.stage]}${share}`;
}

// Share of the campaign's money that came from people giving $200 or less.
function smallShare(person: Candidate): number | null {
  const money = person.money;
  // Earlier years' donations are not split by size, so they are left out of both sides.
  const split = money ? money.total - money.sources.earlier : 0;
  return money && split > 0 && money.sources.small + money.sources.large > 0 ? Math.round((money.sources.small / split) * 100) : null;
}

function Card({ person, early, matched }: { person: Candidate; early: boolean; matched: RaceMatch }) {
  const office = person.office;
  return (
    <li className="card">
      <Face photo={person.photo} name={person.name} size={64} />
      <div>
        <h3><Link href={`/candidate/${person.id}`}>{person.name}</Link></h3>
        <p className="partyline">
          <span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.party_name}</span>
          {person.incumbent && <span className="tag">Incumbent</span>}
          {fate(person, early) && (person.status && person.status_source
            ? <a className="tag" href={person.status_source}>{fate(person, early)}</a>
            : <span className="tag">{fate(person, early)}{stayed(person) && (
                <span className="info" tabIndex={0} role="note" aria-label={stayed(person)!}>
                  <Info size={12} strokeWidth={2.5} aria-hidden="true" />
                  <span className="infotip" aria-hidden="true">{stayed(person)}</span>
                </span>
              )}</span>)}
        </p>
        <p className="soft small">
          {person.age != null && `Age ${person.age} · `}
          {office ? `${office.title}, ${office.state}, ${years(office)}` : person.role ?? "No elected office on file"}
        </p>
        <p className="soft small">
          {person.votes_on_record > 0 ? `${person.votes_on_record.toLocaleString("en-US")} votes on record` : noVotes(office)}
          {person.status && person.raised == null ? " · Not registered with the FEC yet" : person.raised != null || person.money ? ` · Raised ${money(person.raised)}` : ""}
          {smallShare(person) !== null && ` · ${smallShare(person)}% from small donors`}
        </p>
        <MatchLine state={matched} personId={person.id} />
        {person.photo && <p className="credit"><a href={person.photo}>Photo: {photoCredit(person.photo)}</a></p>}
      </div>
    </li>
  );
}
