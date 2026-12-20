"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { effectivePosition } from "../lib/match";
import type { Positions } from "../lib/match";
import { axisEstimate, replay, withRaceIssues } from "../lib/quiz";
import type { Axis, Bank, Profile, RaceIssue } from "../lib/quiz";
import { load } from "../lib/store";
import { at } from "../lib/base";
import { IssueIcon } from "./IssueIcon";
import type { Stand } from "../lib/data";
import { StandItem } from "./StandItem";

// The candidates side by side on each issue, the issues they differ on most
// first, as a grid of cards. One line per person, so dots never sit on top of
// each other. A dot is a button: it opens what that position rests on.

type Person = { id: number; name: string; party: string | null; positions: Positions };
type Placed = { person: Person; value: number; said: boolean };
type Issue = { axis: Axis; placed: Placed[]; range: number };
type State = { bank: Bank; people: Person[]; profile: Profile | null; trial: boolean } | null;

const FIRST = 6;
const left = (value: number) => `${((value + 1) / 2) * 100}%`;
const anchor = (axis: Axis, value: number) => axis.anchors[Math.round((value + 1) * 2)];
const surname = (name: string) => name.replace(/,? (Jr\.?|Sr\.?|I+|IV)$/, "").split(" ").slice(-1)[0];

export function RaceIssues({ raceId, only = null }: { raceId: string; only?: number[] | null }) {
  const [state, setState] = useState<State>(null);
  const [all, setAll] = useState(false);

  useEffect(() => {
    Promise.all([
      fetch(at("/data/bank.json")).then((r) => r.json()),
      fetch(at(`/data/race/${raceId}.json`)).then((r) => r.json()),
    ]).then(([base, race]: [Bank, { candidates: Person[]; positions_trial?: boolean; issues?: RaceIssue[] }]) => {
      const bank = withRaceIssues(base, race.issues);
      const saved = load(bank.version);
      const done = saved.answers.length > 0;
      setState({ bank, people: race.candidates, profile: done ? replay(bank, saved.answers) : null, trial: Boolean(race.positions_trial) });
    }).catch(() => {});
  }, [raceId]);

  if (!state) return <div className="notice" aria-busy="true"><h3>Issue by issue</h3></div>;
  const people = state.people.filter((person) => !only || only.includes(person.id));
  const issues: Issue[] = state.bank.axes.map((axis) => {
    const placed = people.flatMap((person) => {
      const position = effectivePosition(person.positions?.[axis.id]);
      return position ? [{ person, value: position.value, said: position.kind === "stated" }] : [];
    });
    const values = placed.map((item) => item.value);
    return { axis, placed, range: values.length ? Math.max(...values) - Math.min(...values) : 0 };
  }).filter((issue) => issue.placed.length > 0)
    .sort((x, y) => Number(y.axis.topic === "race") - Number(x.axis.topic === "race") || Number(y.placed.length > 1) - Number(x.placed.length > 1) || y.range - x.range || y.placed.length - x.placed.length);

  if (issues.length === 0) {
    return <div className="notice"><h3>Issue by issue</h3><p className="soft small">Nothing on file yet for these candidates.</p></div>;
  }
  const shown = all ? issues : issues.slice(0, FIRST);
  const hidden = issues.length - shown.length;
  return (
    <section>
      <h2 className="sub">Issue by issue</h2>
      <p className="soft small">Where they differ most comes first. Select a dot to see what it rests on.{state.trial && " Trial run: only part of each record has been read."}</p>
      <p className="soft small standkey">
        <span className="dot" aria-hidden="true" /> by votes and bills
        <span className="dot hollow" aria-hidden="true" /> by what they say
        {state.profile && <><span className="youkey" aria-hidden="true" /> you, from your quiz answers</>}
      </p>
      {!state.profile && <p className="small" style={{ marginTop: "0.4rem" }}><Link href={`/quiz?race=${raceId}`}>Take the quiz</Link> to see yourself on these lines.</p>}
      <div className="issuegrid">
        {shown.map((issue) => <IssueBlock key={issue.axis.id} issue={issue} profile={state.profile} />)}
      </div>
      {hidden > 0 && (
        <button className="showmore" onClick={() => setAll(true)}>Show {hidden} more {hidden === 1 ? "issue" : "issues"}</button>
      )}
    </section>
  );
}

// Each candidate's file holds what their positions rest on. Fetched once, when first asked for.
const stands = new Map<number, Promise<Stand[]>>();
const standsOf = (id: number) => {
  if (!stands.has(id)) {
    stands.set(id, fetch(at(`/data/candidate/${id}.json`)).then((r) => r.json()).then((file) => file.stands ?? []));
  }
  return stands.get(id)!;
};

function Reasons({ axis, item, onClose }: { axis: Axis; item: Placed; onClose: () => void }) {
  const { person, value, said } = item;
  const [stand, setStand] = useState<Stand | null | undefined>(undefined);
  useEffect(() => {
    let current = true;
    setStand(undefined);
    standsOf(person.id).then((all) => { if (current) setStand(all.find((entry) => entry.axis === axis.id) ?? null); })
      .catch(() => { if (current) setStand(null); });
    return () => { current = false; };
  }, [person.id, axis.id]);
  const evidence = (stand?.evidence ?? []).filter((entry) => (entry.kind === "stated") === said);
  const basis = stand && (said ? stand.stated : stand.record);
  const reported = evidence.some((entry) => entry.reported);
  return (
    <div className="reasons" role="region" aria-label={`Why ${person.name} is placed here`}>
      <button className="close" onClick={onClose} aria-label="Close">×</button>
      <p className="who3">{person.name}</p>
      <p className="where">{anchor(axis, value)}</p>
      <p className="soft small">
        {said ? (reported ? "From positions reported about them." : "From what they say.") : "From their votes and bills."}
        {basis && ` Rests on ${basis.count} ${basis.count === 1 ? "item" : "items"}${basis.count > evidence.length ? "; newest shown" : ""}.`}
      </p>
      {stand === undefined && <p className="soft small" aria-busy="true">Loading…</p>}
      {stand !== undefined && evidence.length === 0 && <p className="soft small">The items behind this are not on file.</p>}
      {evidence.length > 0 && <ul className="why">{evidence.map((entry, index) => <StandItem key={index} item={entry} />)}</ul>}
      <p className="small"><Link href={`/candidate/${person.id}`}>Everything on {person.name}</Link></p>
    </div>
  );
}

function IssueBlock({ issue, profile }: { issue: Issue; profile: Profile | null }) {
  const { axis, placed } = issue;
  const mine = profile ? axisEstimate(profile, axis.id) : null;
  const you = mine && !mine.ignored && mine.certainty > 0 ? Math.max(-1, Math.min(1, mine.mean)) : null;
  const [open, setOpen] = useState<number | null>(null);
  const chosen = placed.find((item) => item.person.id === open) ?? null;
  return (
    <div className="issue">
      <h3><IssueIcon axis={axis.id} />{axis.name}{axis.topic === "race" && <span className="tag local">Only in this race</span>}</h3>
      <div className="poles"><span>{axis.a}</span><span>{axis.b}</span></div>
      <ul>
        {you !== null && (
          <li>
            <span className="who2 you">You</span>
            <Line value={you} label={`You: ${anchor(axis, you)}`} you youAt={you} />
          </li>
        )}
        {[...placed].sort((x, y) => x.value - y.value).map(({ person, value, said }) => (
          <li key={person.id}>
            <Link className="who2" href={`/candidate/${person.id}`}>
              {surname(person.name)} <span className={`party p-${(person.party ?? "").toLowerCase()}`}>{(person.party ?? "").charAt(0)}</span>
            </Link>
            <Line value={value} label={`${person.name}: ${anchor(axis, value)}${said ? " (from what they say)" : ""}`} hollow={said} youAt={you}
                  pressed={open === person.id} onPress={() => setOpen(open === person.id ? null : person.id)} />
          </li>
        ))}
      </ul>
      {chosen && <Reasons axis={axis} item={chosen} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Line({ value, label, hollow = false, you = false, youAt = null, pressed = false, onPress }:
  { value: number; label: string; hollow?: boolean; you?: boolean; youAt?: number | null; pressed?: boolean; onPress?: () => void }) {
  const mark = `mark${hollow ? " rough" : ""}${you ? " you" : ""}${pressed ? " on" : ""}`;
  return (
    <span className="rail thin" title={label}>
      <span className="tick" style={{ left: "50%" }} />
      {youAt !== null && <span className="youline" style={{ left: left(youAt) }} aria-hidden="true" />}
      {you ? null : onPress
        ? <button className={mark} style={{ left: left(value) }} aria-label={`${label}. Show why.`} aria-expanded={pressed} onClick={onPress} />
        : <span className={mark} style={{ left: left(value) }} role="img" aria-label={label} />}
    </span>
  );
}
