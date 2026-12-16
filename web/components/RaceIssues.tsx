"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { effectivePosition } from "../lib/match";
import type { Positions } from "../lib/match";
import { axisEstimate, coreQuestions, replay } from "../lib/quiz";
import type { Axis, Bank, Profile } from "../lib/quiz";
import { load } from "../lib/store";
import { at } from "../lib/base";

// The candidates side by side on each issue, the issues they differ on most
// first. One line per person, so dots never sit on top of each other.

type Person = { id: number; name: string; party: string | null; positions: Positions };
type Placed = { person: Person; value: number; said: boolean };
type Issue = { axis: Axis; placed: Placed[]; range: number };
type State = { bank: Bank; people: Person[]; profile: Profile | null; trial: boolean } | null;

const FIRST = 5;
const left = (value: number) => `${((value + 1) / 2) * 100}%`;
const anchor = (axis: Axis, value: number) => axis.anchors[Math.round((value + 1) * 2)];
const surname = (name: string) => name.replace(/,? (Jr\.?|Sr\.?|I+|IV)$/, "").split(" ").slice(-1)[0];

export function RaceIssues({ raceId, only = null }: { raceId: string; only?: number[] | null }) {
  const [state, setState] = useState<State>(null);

  useEffect(() => {
    Promise.all([
      fetch(at("/data/bank.json")).then((r) => r.json()),
      fetch(at(`/data/race/${raceId}.json`)).then((r) => r.json()),
    ]).then(([bank, race]: [Bank, { candidates: Person[]; positions_trial?: boolean }]) => {
      const saved = load(bank.version);
      const done = saved.answers.length >= coreQuestions(bank).length;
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
    .sort((x, y) => Number(y.placed.length > 1) - Number(x.placed.length > 1) || y.range - x.range || y.placed.length - x.placed.length);

  if (issues.length === 0) {
    return <div className="notice"><h3>Issue by issue</h3><p className="soft small">Nothing on file yet for these candidates.</p></div>;
  }
  const first = issues.slice(0, FIRST), rest = issues.slice(FIRST);
  return (
    <section>
      <h2 className="sub">Issue by issue</h2>
      <p className="soft small">Where they differ most comes first.{state.trial && " Trial run: only part of each record has been read."}</p>
      {!state.profile && <p className="small" style={{ marginTop: "0.4rem" }}><Link href={`/quiz?race=${raceId}`}>Take the quiz</Link> to see yourself on these lines.</p>}
      {first.map((issue) => <IssueBlock key={issue.axis.id} issue={issue} profile={state.profile} />)}
      {rest.length > 0 && (
        <details className="more">
          <summary>Show {rest.length} more {rest.length === 1 ? "issue" : "issues"}</summary>
          {rest.map((issue) => <IssueBlock key={issue.axis.id} issue={issue} profile={state.profile} />)}
        </details>
      )}
    </section>
  );
}

function IssueBlock({ issue, profile }: { issue: Issue; profile: Profile | null }) {
  const { axis, placed } = issue;
  const mine = profile ? axisEstimate(profile, axis.id) : null;
  const you = mine && !mine.ignored && mine.certainty > 0 ? Math.max(-1, Math.min(1, mine.mean)) : null;
  return (
    <div className="issue">
      <h3>{axis.name}</h3>
      <div className="poles"><span>{axis.a}</span><span>{axis.b}</span></div>
      <ul>
        {you !== null && (
          <li>
            <span className="who2 you">You</span>
            <Line value={you} label={`You: ${anchor(axis, you)}`} you />
          </li>
        )}
        {[...placed].sort((x, y) => x.value - y.value).map(({ person, value, said }) => (
          <li key={person.id}>
            <Link className="who2" href={`/candidate/${person.id}`}>
              {surname(person.name)} <span className={`party p-${(person.party ?? "").toLowerCase()}`}>{(person.party ?? "").charAt(0)}</span>
            </Link>
            <Line value={value} label={`${person.name}: ${anchor(axis, value)}${said ? " (from what they say)" : ""}`} hollow={said} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function Line({ value, label, hollow = false, you = false }: { value: number; label: string; hollow?: boolean; you?: boolean }) {
  return (
    <span className="rail thin" role="img" aria-label={label} title={label}>
      <span className="tick" style={{ left: "50%" }} />
      <span className={`mark${hollow ? " rough" : ""}${you ? " you" : ""}`} style={{ left: left(value) }} />
    </span>
  );
}
