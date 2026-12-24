"use client";

import Link from "./Go";
import { useEffect, useState } from "react";
import { issueMatch, match } from "../lib/match";
import type { Match, Positions } from "../lib/match";
import { byImportance } from "../lib/results";
import { pickedTopics, singles } from "../lib/picks";
import { IMPORTANT, coreQuestions, replay, withRaceIssues } from "../lib/quiz";
import type { Axis, Bank, RaceIssue } from "../lib/quiz";
import { CORE, answered, load } from "../lib/store";
import { at } from "../lib/base";
import { Lines } from "./Wait";

type Person = { id: number; name: string; party_name: string; positions: Positions };
type Row = { person: Person; result: Match; picked: (number | null)[] };       // closeness on each issue picked by itself
type State =
  | { kind: "loading" }
  | { kind: "no_positions" }
  | { kind: "no_quiz" }
  | { kind: "matches"; rows: Row[]; bank: Bank; issues: Axis[]; blank: Person[]; trial: boolean };

const percent = (share: number) => `${Math.round(share * 100)}%`;

export type RaceMatch = State;

// Reads the saved quiz and scores everyone in the race against it. The candidates
// section uses this to show each person's match on their own card.
export function useRaceMatch(raceId: string, placed: boolean): State {
  const [state, setState] = useState<State>({ kind: placed ? "loading" : "no_positions" });

  useEffect(() => {
    if (!placed) return;
    if (answered() < CORE) return setState({ kind: "no_quiz" });
    Promise.all([
      fetch(at("/data/bank.json")).then((r) => r.json()),
      fetch(at(`/data/race/${raceId}.json`)).then((r) => r.json()),
    ]).then(([base, race]: [Bank, { candidates: Person[]; positions_trial?: boolean; issues?: RaceIssue[] }]) => {
      const bank = withRaceIssues(base, race.issues);
      const scored = race.candidates.filter((person) => Object.keys(person.positions ?? {}).length > 0);
      if (scored.length === 0) return setState({ kind: "no_positions" });
      const blank = race.candidates.filter((person) => !scored.includes(person));
      const saved = load(bank.version);
      if (saved.answers.length < coreQuestions(bank).length) return setState({ kind: "no_quiz" });
      const importance = Object.fromEntries(saved.important.map((topic) => [topic, IMPORTANT]));
      const profile = replay(bank, saved.answers, importance);
      const issues = singles(bank, saved.important);
      const rows = scored.map((person) => ({ person, result: match(profile, person.positions, bank),
        picked: issues.map((axis) => issueMatch(profile, person.positions, axis.id)) }));
      rows.sort((x, y) => (y.result.score ?? -1) - (x.result.score ?? -1));
      setState({ kind: "matches", rows, bank: { ...bank, topics: byImportance(bank.topics, pickedTopics(bank, saved.important)) }, issues, blank, trial: Boolean(race.positions_trial) });
    }).catch(() => setState({ kind: "no_positions" }));
  }, [raceId, placed]);
  return state;
}

// The line above the candidates: what the match numbers are, or how to get them.
export function MatchIntro({ state, raceId }: { state: State; raceId: string }) {
  if (state.kind === "loading") return <div className="wait-match" aria-busy="true"><Lines rows={2} /></div>;
  if (state.kind === "no_positions") {
    return <p className="soft small matchintro">Match scores are not available yet for this race: candidates’ positions are still being worked out. <Link href="/quiz">Take the quiz now</Link> so your side is ready.</p>;
  }
  if (state.kind === "no_quiz") {
    return (
      <div className="notice matchintro">
        <h3>How you match</h3>
        <p className="soft small">Answer 13 questions to see who in this race is closest to you.</p>
        <div className="actions" style={{ margin: "0.75rem 0 0" }}><Link className="primary" href={`/quiz?race=${raceId}`}>See how you match</Link></div>
      </div>
    );
  }
  return (
    <p className="soft small matchintro">
      Closest to you first. Tap a score to see it by topic.
      {state.trial && " Trial run: positions come from a sample of votes and statements, not yet checked by a person."}
      {" "}<Link href={`/quiz?race=${raceId}`}>Sharpen for this race</Link>
      {" · "}<a href={at("/how/#match")}>How matching works</a>
    </p>
  );
}

// One candidate's match, on their card.
export function MatchLine({ state, personId }: { state: State; personId: number }) {
  if (state.kind !== "matches") return null;
  const row = state.rows.find((item) => item.person.id === personId);
  if (!row) return <p className="soft small cardmatch none">No positions on file, so no match score.</p>;
  const { result } = row;
  return (
    <details className="cardmatch">
      <summary>
        <span className="score">{result.score === null ? "–" : percent(result.score)}</span>
        <span>
          <span className="soft small matchnote">
            {result.score === null ? "Too few issues in common to compare"
              : result.limited ? `Limited match: ${basis(result).toLowerCase()}, ${count(result)}` : `Match. ${basis(result)}, ${count(result)}`}
          </span>
          <span className="topicrow" aria-hidden="true">
            {state.bank.topics.map((topic) => <Square key={topic.id} score={result.topics[topic.id].score} />)}
          </span>
        </span>
      </summary>
      {state.issues.length > 0 && (
        <>
          <p className="small soft listhead">Issues you picked</p>
          <ul className="topiclist">
            {state.issues.map((axis, index) => (
              <li key={axis.id}>
                <Square score={row.picked[index]} />
                <span>{axis.name}</span>
                <span className="soft">{row.picked[index] === null ? "No position" : percent(row.picked[index]!)}</span>
              </li>
            ))}
          </ul>
          <p className="small soft listhead">By topic</p>
        </>
      )}
      <ul className="topiclist">
        {state.bank.topics.map((topic) => {
          const score = result.topics[topic.id].score;
          return (
            <li key={topic.id}>
              <Square score={score} />
              <span>{topic.name}</span>
              <span className="soft">{score === null ? "No position" : percent(score)}</span>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

const count = (result: Match) => {
  const issues = result.usedRecord + result.usedStated;
  return `${issues} ${issues === 1 ? "issue" : "issues"}`;
};

function basis(result: Match): string {
  if (result.usedStated === 0) return "Based on their record";
  if (result.usedRecord === 0) return "Based on what they say";
  return "Based on their record and what they say";
}

// Closeness on one topic: the square fills from the bottom. Empty outline = no position found.
function Square({ score }: { score: number | null }) {
  return (
    <i className={`sq${score === null ? " none" : ""}`}>
      {score !== null && <b style={{ height: `${Math.round(score * 100)}%` }} />}
    </i>
  );
}
