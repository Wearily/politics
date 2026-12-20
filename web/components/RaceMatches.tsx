"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { match } from "../lib/match";
import type { Match, Positions } from "../lib/match";
import { IMPORTANT, coreQuestions, replay, withRaceIssues } from "../lib/quiz";
import type { Bank, RaceIssue } from "../lib/quiz";
import { load } from "../lib/store";
import { at } from "../lib/base";

type Person = { id: number; name: string; party_name: string; positions: Positions };
type Row = { person: Person; result: Match };
type State =
  | { kind: "loading" }
  | { kind: "no_positions" }
  | { kind: "no_quiz" }
  | { kind: "matches"; rows: Row[]; bank: Bank; blank: Person[]; trial: boolean };

const percent = (share: number) => `${Math.round(share * 100)}%`;

export function RaceMatches({ raceId, only = null }: { raceId: string; only?: number[] | null }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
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
      const rows = scored.map((person) => ({ person, result: match(profile, person.positions, bank) }));
      // Candidates with a number first, closest at the top; the rest keep their order.
      rows.sort((x, y) => (y.result.score ?? -1) - (x.result.score ?? -1));
      setState({ kind: "matches", rows, bank, blank, trial: Boolean(race.positions_trial) });
    }).catch(() => setState({ kind: "no_positions" }));
  }, [raceId]);

  if (state.kind === "loading") return <div className="notice" aria-busy="true"><h3>How you match</h3></div>;
  if (state.kind === "no_positions") {
    return (
      <div className="notice">
        <h3>How you match</h3>
        <p className="soft small">Not available yet. Candidates’ positions are still being worked out.</p>
        <p className="small" style={{ marginTop: "0.4rem" }}><Link href="/quiz">Take the quiz now</Link> so your side is ready.</p>
      </div>
    );
  }
  if (state.kind === "no_quiz") {
    return (
      <div className="notice">
        <h3>How you match</h3>
        <p className="soft small">Answer 13 questions to see who in this race is closest to you.</p>
        <div className="actions" style={{ margin: "0.75rem 0 0" }}><Link className="primary" href={`/quiz?race=${raceId}`}>See how you match</Link></div>
      </div>
    );
  }
  return (
    <section className="matches">
      <h2 className="sub">How you match</h2>
      {state.trial && (
        <p className="soft small" style={{ margin: "0 0 0.6rem" }}>
          Trial run. These positions come from a sample of votes and a few lines from or about each campaign,
          and have not been checked by a person.
        </p>
      )}
      <ol>
        {state.rows.filter(({ person }) => !only || only.includes(person.id)).map(({ person, result }) => (
          <li key={person.id}>
            <details>
              <summary>
                <span className="score">{result.score === null ? "–" : percent(result.score)}</span>
                <span>
                  <Link className="matchname" href={`/candidate/${person.id}`}>{person.name}</Link>
                  <span className="soft small matchnote">
                    {person.party_name} · {result.score === null ? "Too few issues in common to compare"
                      : result.limited ? `Limited: ${basis(result).toLowerCase()}, ${count(result)}` : `${basis(result)}, ${count(result)}`}
                  </span>
                  <span className="topicrow" aria-hidden="true">
                    {state.bank.topics.map((topic) => <Square key={topic.id} score={result.topics[topic.id].score} />)}
                  </span>
                </span>
              </summary>
              <ul className="topiclist">
                {state.bank.topics.map((topic) => {
                  const score = result.topics[topic.id].score;
                  return (
                    <li key={topic.id}>
                      <Square score={score} />
                      <span>{topic.name}</span>
                      <span className="soft">{score === null ? "No position found" : percent(score)}</span>
                    </li>
                  );
                })}
              </ul>
            </details>
          </li>
        ))}
      </ol>
      {(() => {
        const missing = state.blank.filter((person) => !only || only.includes(person.id));
        if (missing.length === 0) return null;
        const shown = missing.slice(0, 4).map((person) => person.name).join(", ");
        return (
          <p className="soft small" style={{ margin: "0 0 0.6rem" }}>
            Nothing on file yet for {shown}{missing.length > 4 ? ` and ${missing.length - 4} more` : ""}, so they cannot be compared.
          </p>
        );
      })()}
      <p className="soft small">Agreement on the issues you answered, counted more where you said it matters. Tap a candidate for topics.</p>
      <div className="actions"><Link className="secondary" href={`/quiz?race=${raceId}`}>Sharpen for this race</Link></div>
    </section>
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
