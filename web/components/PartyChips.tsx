"use client";

import { PARTIES, partyKey } from "../lib/people";
import type { PartyKey } from "../lib/people";

// "All 110 · Democrat 52 · Republican 58": narrows a list to one party. Draws
// nothing where the list has only one.
export function PartyChips({ codes, value, onChange, label, total = codes.length }: { codes: (string | null)[]; value: PartyKey | ""; onChange: (value: PartyKey | "") => void; label: string; total?: number }) {
  const count = (key: PartyKey) => codes.filter((code) => partyKey(code) === key).length;
  const present = (Object.keys(PARTIES) as PartyKey[]).filter((key) => count(key) > 0);
  if (present.length < 2) return null;
  return (
    <div className="chips field" role="group" aria-label={label}>
      <button type="button" aria-pressed={value === ""} onClick={() => onChange("")}>All {total}</button>
      {present.map((key) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(value === key ? "" : key)}>{PARTIES[key]} {count(key)}</button>
      ))}
    </div>
  );
}
