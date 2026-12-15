"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { at } from "../lib/base";
import { gap, gaps, layout } from "../lib/map";
import type { Sparse } from "../lib/map";
import { effectivePosition } from "../lib/match";
import type { Positions } from "../lib/match";
import { axisEstimate } from "../lib/quiz";
import type { Bank, Profile } from "../lib/quiz";

type Person = { id: number; name: string; party_name: string; state: string; race: string; positions: Positions };
type File = { trial: boolean; people: Person[] };

const SURE = 0.3;      // how settled one of your own positions must be to count
const NAMED = 5;       // how many of the closest people are named on the map
const SIZE = 320, PAD = 26;

export function BeliefMap({ bank, profile }: { bank: Bank; profile: Profile }) {
  const [file, setFile] = useState<File | null>(null);
  useEffect(() => {
    fetch(at("/data/people.json")).then((r) => r.json()).then(setFile).catch(() => setFile({ trial: false, people: [] }));
  }, []);

  const mine: Sparse = useMemo(() => {
    const found: Sparse = {};
    for (const axis of bank.axes) {
      const estimate = axisEstimate(profile, axis.id);
      if (!estimate.ignored && estimate.certainty >= SURE) found[axis.id] = estimate.mean;
    }
    return found;
  }, [bank, profile]);

  const drawn = useMemo(() => {
    if (!file) return null;
    const others = file.people.map((person) => {
      const sparse: Sparse = {};
      for (const [axis, data] of Object.entries(person.positions)) {
        const position = effectivePosition(data);
        if (position) sparse[axis] = position.value;
      }
      return { person, sparse, away: gap(mine, sparse) };
    }).filter((entry) => entry.away !== null);
    if (others.length < 3) return { others: [], points: [] as [number, number][] };
    const points = layout(gaps([mine, ...others.map((entry) => entry.sparse)]));
    return { others, points };
  }, [file, mine]);

  if (!drawn) return <div className="notice" aria-busy="true"><h3>You among the candidates</h3></div>;
  if (drawn.others.length < 3) {
    return (
      <div className="notice">
        <h3>You among the candidates</h3>
        <p className="soft small">Not enough to draw yet. Answer more questions, or check back as more candidates’ positions are worked out.</p>
      </div>
    );
  }

  const xs = drawn.points.map((p) => p[0]), ys = drawn.points.map((p) => p[1]);
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) || 1;
  const midX = (Math.max(...xs) + Math.min(...xs)) / 2, midY = (Math.max(...ys) + Math.min(...ys)) / 2;
  const place = ([x, y]: [number, number]) =>
    [SIZE / 2 + ((x - midX) / span) * (SIZE - 2 * PAD), SIZE / 2 + ((y - midY) / span) * (SIZE - 2 * PAD)];
  const nearest = [...drawn.others.keys()].sort((i, j) => drawn.others[i].away! - drawn.others[j].away!).slice(0, NAMED);
  const [meX, meY] = place(drawn.points[0]);

  return (
    <section className="beliefmap">
      <h2 className="sub">You among the candidates</h2>
      <p className="soft small">
        Each dot is a 2026 Senate candidate. The closer two dots are, the more those two agree across the issues.
        Left, right, up and down mean nothing by themselves.
      </p>
      {file?.trial && <p className="soft small">Trial run: candidates’ positions come from a sample of votes and have not been checked by a person.</p>}
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={`A map of you and ${drawn.others.length} candidates by agreement`}>
        {drawn.others.map((entry, index) => {
          const [x, y] = place(drawn.points[index + 1]);
          const named = nearest.indexOf(index);
          return (
            <g key={entry.person.id}>
              <circle className={named >= 0 ? "near" : "far"} cx={x} cy={y} r={named >= 0 ? 5 : 4}>
                <title>{entry.person.name} ({entry.person.party_name}, {entry.person.state})</title>
              </circle>
              {named >= 0 && <text x={x + 8} y={y + 4}>{named + 1}</text>}
            </g>
          );
        })}
        <circle className="you" cx={meX} cy={meY} r={7} />
        <text className="youlabel" x={meX} y={meY - 11} textAnchor="middle">You</text>
      </svg>
      <ol className="nearest">
        {nearest.map((index) => {
          const { person, away } = drawn.others[index];
          return (
            <li key={person.id}>
              <Link href={`/candidate/${person.id}`}>{person.name}</Link>
              <span className="soft small"> {person.party_name}, <Link href={`/race/${person.race}`}>{person.state}</Link> · agrees with you on about {Math.round((1 - away! / 2) * 100)}%</span>
            </li>
          );
        })}
      </ol>
      <p className="soft small">The numbered dots are the five closest to you. {drawn.others.length} candidates are drawn; more appear as their records are worked out.</p>
    </section>
  );
}
