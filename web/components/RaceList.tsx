"use client";

import Link from "./Go";
import { useEffect, useState } from "react";
import { match } from "../lib/match";
import type { Positions } from "../lib/match";
import { IMPORTANT, coreQuestions, replay } from "../lib/quiz";
import type { Bank } from "../lib/quiz";
import { CORE, answered, load } from "../lib/store";
import { at } from "../lib/base";
import { partyKey } from "../lib/people";
import type { PartyKey } from "../lib/people";
import { PartyChips } from "./PartyChips";

// The list of races. Once the quiz is done, each race also names the
// candidate closest to the reader among those with enough on file.

export type RaceRow = { id: string; state: string; special: boolean; line: string; winner: { name: string; party: string | null } | null };
type Closest = Record<string, { name: string; score: number }>;

export function RaceList({ rows }: { rows: RaceRow[] }) {
  const [closest, setClosest] = useState<Closest>({});
  const [party, setParty] = useState<PartyKey | "">("");
  const won = rows.filter((row) => row.winner);
  const listed = party ? won.filter((row) => partyKey(row.winner!.party) === party) : rows;

  useEffect(() => {
    if (answered() < CORE) return;      // nothing to compare with, so nothing to load
    Promise.all([
      fetch(at("/data/bank.json")).then((r) => r.json()),
      fetch(at("/data/people.json")).then((r) => r.json()),
    ]).then(([bank, file]: [Bank, { people: { name: string; race: string | null; also?: string[]; positions: Positions }[] }]) => {
      const saved = load(bank.version);
      if (saved.answers.length < coreQuestions(bank).length) return;
      const profile = replay(bank, saved.answers, Object.fromEntries(saved.important.map((topic) => [topic, IMPORTANT])));
      const best: Closest = {};
      for (const person of file.people) {
        const score = match(profile, person.positions, bank).score;
        for (const id of score === null ? [] : [person.race, ...(person.also ?? [])].filter((id) => id !== null))
          if (score! > (best[id]?.score ?? -1)) best[id] = { name: person.name, score: score! };
      }
      setClosest(best);
    }).catch(() => {});
  }, []);

  return (
    <div>
    {rows.length >= 8 && won.length > 0 && <PartyChips total={rows.length} codes={won.map((row) => row.winner!.party)} value={party} onChange={setParty} label="Won by" />}
    <ul className="racelist">
      {listed.map((row) => (
        <li key={row.id}>
          <Link href={`/race/${row.id}`}>
            <span className="racename">{row.state}{row.special && " (special)"}</span>
            {row.winner
              ? <span className="small">Won by <span className={`party p-${(row.winner.party ?? "").toLowerCase()}`}>{row.winner.name}</span></span>
              : <span className="soft small">{row.line}</span>}
            {closest[row.id] && <span className="soft small closest">Closest to you: {closest[row.id].name}, {Math.round(closest[row.id].score * 100)}%</span>}
          </Link>
        </li>
      ))}
    </ul>
    {Object.keys(closest).length > 0 && <p className="soft small">“Closest to you” looks only at candidates with enough votes or statements on file to compare.</p>}
    </div>
  );
}
