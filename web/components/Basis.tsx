"use client";

import { useState } from "react";
import { at } from "../lib/base";
import type { Stand, StandEvidence } from "../lib/data";
import { StandItem } from "./StandItem";
import { Lines } from "./Wait";

const files = new Map<number, Promise<Stand[]>>();       // one download per person, however many issues are opened

function standsOf(person: number): Promise<Stand[]> {
  const known = files.get(person);
  if (known) return known;
  const asked = fetch(at(`/data/candidate/${person}.json`)).then((r) => {
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }).then((file) => (file.stands ?? []) as Stand[]);
  asked.catch(() => files.delete(person));
  files.set(person, asked);
  return asked;
}

// The votes, bills and quotes a position rests on, read when they are asked for,
// so a long record does not weigh down every page.
export function Basis({ person, axis, summary, more }: { person: number; axis: string; summary: string; more: boolean }) {
  const [evidence, setEvidence] = useState<StandEvidence[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [asked, setAsked] = useState(false);
  const load = () => {
    if (evidence) return;
    setFailed(false);
    setAsked(true);
    standsOf(person).then((stands) => setEvidence(stands.find((stand) => stand.axis === axis)?.evidence ?? []))
      .catch(() => setFailed(true));
  };
  return (
    <details className="basis" onToggle={(event) => event.currentTarget.open && load()}>
      <summary>{summary}</summary>
      {failed && <p className="soft small">Could not load the list. Close this and open it again to retry.</p>}
      {asked && !evidence && !failed && <Lines rows={3} />}
      {evidence && <ul>{evidence.map((item, index) => <StandItem key={index} item={item} />)}</ul>}
      {evidence && more && <p className="soft small">Newest shown.</p>}
    </details>
  );
}
