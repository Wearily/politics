"use client";

import { useEffect, useState } from "react";
import { at } from "../lib/base";

type Line = { id: number | null; name: string; party: string | null; votes: number; share: number; outcome?: string | null };
type Projection = { outlet: string; candidate: number; name: string | null; called_at: string; source: string };
type Contest = {
  stage: string; party: string | null; method: string; status: "counting" | "projected" | "final";
  round: number; rounds: number; expected_share_counted: number | null; updated: string; total_votes: number;
  candidates: Line[]; projections: Projection[]; simulated: boolean; sources: string[];
};

const REFRESH_MS = 30_000;
const STAGE: Record<string, string> = { primary: "Primary", primary_runoff: "Primary runoff", general: "General election", general_runoff: "General runoff" };
const STATUS: Record<string, string> = { counting: "Counting", projected: "Projected", final: "Final" };
const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
const percent = (share: number) => `${(share * 100).toFixed(1)}%`;

// The count for a race, refreshed while the page is open. This panel only
// reports: the "projected" word appears when a named outlet has made a call.
export function RaceResults({ raceId, focus = null, rows = 0 }: { raceId: string; focus?: string | null; rows?: number }) {
  const [contests, setContests] = useState<Contest[] | null | "none">(null);

  useEffect(() => {
    let stopped = false;
    const load = () => fetch(at(`/data/results/${raceId}.json`), { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (stopped) return;
        setContests(data?.contests ?? "none");
        // A finished count does not change, so stop asking.
        if (data?.contests?.length && data.contests.every((contest: Contest) => contest.status === "final")) clearInterval(timer);
      })
      .catch(() => { if (!stopped) setContests((old) => old ?? "none"); });
    const timer = setInterval(load, REFRESH_MS);
    load();
    return () => { stopped = true; clearInterval(timer); };
  }, [raceId]);

  if (contests === null) return <div className={rows ? "wait-results" : undefined} aria-busy="true" style={{ ["--rows" as string]: rows }} />;
  if (contests === "none") return <p className="soft small results-none">Results are not loaded yet.</p>;
  // The contest the reader picked, if any; otherwise the latest stage.
  const picked = contests.find((contest) => `${contest.stage}:${contest.party ?? ""}` === focus);
  const latest = picked ?? contests[contests.length - 1];
  const earlier = picked ? [] : contests.slice(0, -1).reverse();
  return (
    <section className="results">
      <h2 className="sub">Results</h2>
      <ContestView contest={latest} />
      {earlier.length > 0 && (
        <details className="more">
          <summary>Earlier rounds: {earlier.map(label).join(", ")}</summary>
          {earlier.map((contest) => <ContestView key={label(contest)} contest={contest} />)}
        </details>
      )}
    </section>
  );
}

const PARTY: Record<string, string> = { DEM: "Democratic", REP: "Republican" };
const label = (contest: Contest) => `${contest.party ? `${PARTY[contest.party] ?? contest.party} ` : ""}${STAGE[contest.stage].toLowerCase()}`;
const OUTCOME: Record<string, string> = { won: "Won", advanced: "Advanced" };

function ContestView({ contest }: { contest: Contest }) {
  const top = contest.candidates[0]?.votes ?? 0;
  const final = contest.status === "final";
  // Every vote is in, yet no source or outlet names a winner.
  const unsettled = contest.status === "counting" && (contest.expected_share_counted ?? 0) >= 1 && contest.projections.length === 0;
  const sentence = label(contest);
  return (
    <div className="contest">
      {contest.simulated && <p className="simulated">Simulated count for testing. These are not real results.</p>}
      <p className="resultline" aria-live={final ? undefined : "polite"}>
        <span className={`status s-${contest.status}`}>{unsettled ? "No winner named" : STATUS[contest.status]}</span>
        <span className="soft small">
          {sentence.charAt(0).toUpperCase() + sentence.slice(1)}
          {unsettled && " · all votes reported, but our source does not name a winner"}
          {!final && !unsettled && contest.expected_share_counted !== null && ` · ${Math.round(contest.expected_share_counted * 100)}% of expected vote in`}
          {!final && !unsettled && ` · updated ${clock(contest.updated)}`}
        </span>
      </p>
      {contest.rounds > 1 && <p className="soft small">Ranked-choice count, round {contest.round} of {contest.rounds}{final ? "" : " so far"}.</p>}
      <ul className="tally">
        {contest.candidates.map((line) => (
          <li key={line.id ?? "other"}>
            <span className="tallyname">
              <span className={`party p-${(line.party ?? "").toLowerCase()}`}>{line.name}</span>
              {line.outcome && OUTCOME[line.outcome] && <span className="tag">{OUTCOME[line.outcome]}</span>}
            </span>
            <span className="tallynum">{contest.total_votes > 0 ? percent(line.share) : ""}</span>
            <span className="tallyvotes soft small">{contest.total_votes > 0 ? line.votes.toLocaleString("en-US") : "Unopposed, no count given"}</span>
            <span className="bar2"><i style={{ width: `${top ? (line.votes / top) * 100 : contest.total_votes > 0 ? 0 : 100}%` }} /></span>
          </li>
        ))}
      </ul>
      {contest.sources.length > 0 && (
        <p className="soft small">
          Source: {contest.sources.map((url) => <a key={url} href={url}>{new URL(url).hostname.replace(/^(www|en)\./, "")}</a>)}
        </p>
      )}
      {((!final && !unsettled) || contest.projections.length > 0) && (
        <>
          <h3 className="listhead">Who has projected a winner</h3>
          {contest.projections.length === 0
            ? <p className="soft small">No outlet has projected this race.</p>
            : (
              <ul className="calls">
                {contest.projections.map((call) => (
                  <li key={call.outlet}>
                    <span className="check" aria-hidden="true">✓</span>
                    <span><b>{call.outlet}</b> projects {call.name ?? "a winner"}</span>
                    <a className="soft small" href={call.source}>{clock(call.called_at)} · source</a>
                  </li>
                ))}
              </ul>
            )}
        </>
      )}
    </div>
  );
}
