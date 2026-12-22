import type { CSSProperties } from "react";
import { TopBar } from "./TopBar";

// The outline of what is on its way: the same blocks at the same size, so the
// page does not move when the real thing lands. No script runs for these; the
// drawing is all in globals.css ("Outlines of what is loading").

const Bit = ({ w, h = 1, round = false }: { w: number | string; h?: number; round?: boolean }) =>
  <i className={round ? "sk round" : "sk"} style={{ width: typeof w === "number" ? `${w}%` : w, height: `${h}rem` } as CSSProperties} />;
const WIDTHS = [92, 78, 85, 64];
const many = (count: number) => Array.from({ length: count }, (_, index) => index);

export function Lines({ rows }: { rows: number }) {
  return <div className="sklines" role="status" aria-busy="true"><span className="unseen">Loading</span>{many(rows).map((row) => <Bit key={row} w={WIDTHS[row % 4]} />)}</div>;
}

export function PairWait({ name }: { name: string }) {
  return (
    <section className="youthem wait-pair" aria-busy="true">
      <h2 className="sub">You and {name}</h2>
      <div className="sklines"><Bit w="9rem" h={3} />{many(6).map((row) => <Bit key={row} w={WIDTHS[row % 4]} h={2.4} />)}</div>
    </section>
  );
}

// One block for each person on the ballot, the height of a counted row.
export function ResultsWait({ rows }: { rows: number }) {
  return (
    <div className={rows ? "wait-results" : undefined} aria-busy="true" style={{ ["--rows" as string]: rows }}>
      {rows > 0 && <><h2 className="sub">Results</h2><div className="skrows">{many(rows).map((row) => <span key={row}><Bit w={[46, 38, 52, 34][row % 4]} /><Bit w={100} h={0.5} /></span>)}</div></>}
    </div>
  );
}

export function IssuesWait() {
  return (
    <section aria-busy="true">
      <h2 className="sub">Issue by issue</h2>
      <Bit w={70} />
      <div className="issuegrid">{many(6).map((card) => <div key={card} className="issue skissue"><Bit w={55} /><Bit w={100} h={0.4} /><Bit w={80} h={0.8} /></div>)}</div>
    </section>
  );
}

export function MapWait() {
  return (
    <section className="beliefmap" aria-busy="true">
      <h2 className="sub">You among the candidates</h2>
      <div className="mapside"><i className="sk skmap" /><Lines rows={6} /></div>
    </section>
  );
}

const Person = () => <span className="skperson"><Bit w="2.5rem" h={2.5} round /><Bit w={60} /></span>;

export function BallotWait({ races }: { races: number }) {
  return (
    <div role="status" aria-busy="true">
      <span className="unseen">Loading your races</span>
      <ul className="ballot">{many(races).map((race) => <li key={race} className="skcard"><Bit w={65} h={1.4} /><Person /><Person /></li>)}</ul>
    </div>
  );
}

export function CompareWait() {
  return (
    <div role="status" aria-busy="true">
      <h1 className="h">Compare candidates</h1>
      <span className="unseen">Loading</span>
      <div className="skpair"><Person /><Person /></div>
      <div className="skrows">{many(6).map((row) => <span key={row}><Bit w={40} /><Bit w={90} h={1.6} /></span>)}</div>
    </div>
  );
}

// The quiz page is one of two things: the next question, or the results of one
// already taken. The mark set before the page is drawn says which (MARK_QUIZ).
export function QuizWait() {
  return (
    <main className="page" aria-busy="true">
      <TopBar />
      <h1 className="unseen">Quiz</h1>
      <div className="skquiz">
        <Bit w={100} h={0.3} />
        <Bit w={30} h={0.8} />
        <Bit w={95} h={1.5} /><Bit w={60} h={1.5} />
        {many(5).map((step) => <Bit key={step} w={100} h={3} />)}
        <Bit w={90} h={1.5} /><Bit w={70} h={1.5} />
      </div>
      <div className="skdone">
        <Bit w={50} h={2} /><Bit w={80} /><Bit w={100} h={3} /><Bit w={100} h={9} /><Bit w={100} h={9} />
      </div>
    </main>
  );
}
