"use client";

import Link from "./Go";
import { useEffect, useState } from "react";
import { effectivePosition, match } from "../lib/match";
import type { Match, Positions } from "../lib/match";
import { IMPORTANT, axisEstimate, coreQuestions, replay } from "../lib/quiz";
import type { Axis, Bank } from "../lib/quiz";
import { isPicked, singles } from "../lib/picks";
import { CORE, answered, load } from "../lib/store";
import { at } from "../lib/base";
import { PairWait } from "./Wait";

// On a candidate's page: how the reader compares with this one person, and
// the issues where the two are closest and furthest apart.

type Pair = { axis: Axis; you: number; them: number; gap: number };
type State = null | { kind: "no_quiz" } | { kind: "ready"; result: Match; pairs: Pair[]; picked: Set<string>; silent: string[] };

const SHOWN = 3;
const MINE = 8;             // the most listed of the issues the reader picked
const SURE = 0.3;           // how settled the reader's answer must be before an issue is listed
const CLOSE = 0.5, FAR = 1; // gaps on the −1..+1 scale: within one step, two steps or more
const anchor = (axis: Axis, value: number) => axis.anchors[Math.round((Math.max(-1, Math.min(1, value)) + 1) * 2)];
const lower = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);
const mine = (text: string) => lower(text).replace(/^supports /, "you support ").replace(/^opposes /, "you oppose ");

export function YouAndThem({ name, raceId, positions }: { name: string; raceId?: string; positions: Positions }) {
  const [state, setState] = useState<State>(null);

  useEffect(() => {
    if (answered() < CORE) return setState({ kind: "no_quiz" });
    fetch(at("/data/bank.json")).then((r) => r.json()).then((bank: Bank) => {
      const saved = load(bank.version);
      if (saved.answers.length < coreQuestions(bank).length) return setState({ kind: "no_quiz" });
      const profile = replay(bank, saved.answers, Object.fromEntries(saved.important.map((topic) => [topic, IMPORTANT])));
      const pairs = bank.axes.flatMap((axis) => {
        const them = effectivePosition(positions[axis.id]);
        const you = axisEstimate(profile, axis.id);
        if (!them || you.ignored || you.certainty < SURE) return [];
        return [{ axis, you: you.mean, them: them.value, gap: Math.abs(you.mean - them.value) }];
      });
      setState({
        kind: "ready", result: match(profile, positions, bank), pairs,
        picked: new Set(bank.axes.filter((axis) => isPicked(saved.important, axis)).map((axis) => axis.id)),
        silent: singles(bank, saved.important).filter((axis) => !effectivePosition(positions[axis.id])).map((axis) => axis.name),
      });
    }).catch(() => {});
  }, [positions]);

  if (Object.keys(positions).length === 0) return null;
  if (!state) return <PairWait name={name} />;
  if (state.kind === "no_quiz") {
    return (
      <div className="notice">
        <h2>You and {name}</h2>
        <p className="soft small">Answer 13 questions to see where you agree and differ.</p>
        <div className="actions" style={{ margin: "0.75rem 0 0" }}><Link className="primary" href={raceId ? `/quiz?race=${raceId}` : "/quiz"}>Take the quiz</Link></div>
      </div>
    );
  }
  const { result, picked, silent } = state;
  const yours = state.pairs.filter((pair) => picked.has(pair.axis.id));
  const pairs = state.pairs.filter((pair) => !picked.has(pair.axis.id));
  const agree = pairs.filter((pair) => pair.gap <= CLOSE).sort((x, y) => x.gap - y.gap).slice(0, SHOWN);
  const differ = pairs.filter((pair) => pair.gap >= FAR).sort((x, y) => y.gap - x.gap).slice(0, SHOWN);
  const issues = result.usedRecord + result.usedStated;
  return (
    <section className="youthem">
      <h2 className="sub">You and {name}</h2>
      <p className="bigscore">
        <b>{result.score === null ? "–" : `${Math.round(result.score * 100)}%`}</b>
        <span className="soft small">{result.score === null ? "Too few issues in common to compare" : `agreement across ${issues} ${issues === 1 ? "issue" : "issues"} you both have a position on`}</span>
      </p>
      {yours.length > 0 && <List title="What matters to you" pairs={yours.slice(0, MINE)} />}
      {silent.length > 0 && <p className="soft small">No position on file: {silent.map(lower).join("; ")}.</p>}
      {agree.length > 0 && <List title="Closest" pairs={agree} />}
      {differ.length > 0 && <List title="Furthest apart" pairs={differ} />}
    </section>
  );
}

function List({ title, pairs }: { title: string; pairs: Pair[] }) {
  return (
    <>
      <h3 className="listhead">{title}</h3>
      <ul className="pairs">
        {pairs.map(({ axis, you, them }) => (
          <li key={axis.id}>
            <b>{axis.name}</b>
            {anchor(axis, you) === anchor(axis, them)
              ? <span className="small">Both: {mine(anchor(axis, them)).replace(/^you /, "")}</span>
              : <span className="small">They: {lower(anchor(axis, them))}. <span className="soft">You: {mine(anchor(axis, you)).replace(/^you /, "")}.</span></span>}
          </li>
        ))}
      </ul>
    </>
  );
}
