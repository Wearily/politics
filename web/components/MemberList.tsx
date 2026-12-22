"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { initials } from "../lib/format";
import { partyKey, words } from "../lib/people";
import type { PartyKey } from "../lib/people";
import { PartyChips } from "./PartyChips";

// Everyone in one chamber, with a box to find a name or district, a party
// filter and three ways to order them.

export type MemberRow = { id: number; name: string; sort: string; party: string | null; district: string; photo: string | null; with_party: number | null; race: string | null; year: number | null; anchor?: string };
const percent = (share: number) => `${Math.round(share * 100)}%`;
const ORDERS = { district: "District", name: "Last name", most: "Most often with party", least: "Least often with party" };
type Order = keyof typeof ORDERS;

export function MemberList({ members, chamber }: { members: MemberRow[]; chamber: string }) {
  const [text, setText] = useState("");
  const [party, setParty] = useState<PartyKey | "">("");
  const [order, setOrder] = useState<Order>("district");
  const scored = members.some((member) => member.with_party !== null);

  const listed = useMemo(() => {
    const typed = words(text).filter((word) => word !== "district");
    const kept = members.filter((member) => {
      if (party && partyKey(member.party) !== party) return false;
      const own = [...words(member.name), ...words(member.district)];
      // a number is a whole district, so "1" is not also 10 and 11
      return typed.every((part) => own.some((word) => (/^\d+$/.test(part) ? word.replace(/[a-z]$/, "") === part || word === part : word.startsWith(part))));
    });
    if (order === "district") return kept;
    if (order === "name") return kept.sort((x, y) => x.sort.localeCompare(y.sort) || x.name.localeCompare(y.name));
    const known = kept.filter((member) => member.with_party !== null).sort((x, y) => (order === "most" ? y.with_party! - x.with_party! : x.with_party! - y.with_party!));
    return [...known, ...kept.filter((member) => member.with_party === null)];
  }, [members, text, party, order]);

  return (
    <>
      <div className="listtools">
        <label><span className="soft small">Find</span>
          <input type="search" value={text} placeholder="Name or district" autoComplete="off" onChange={(event) => setText(event.target.value)} /></label>
        <label><span className="soft small">Order</span>
          <select aria-label="Order" value={order} onChange={(event) => setOrder(event.target.value as Order)}>
            {(Object.keys(ORDERS) as Order[]).filter((key) => scored || key === "district" || key === "name").map((key) => <option key={key} value={key}>{ORDERS[key]}</option>)}
          </select></label>
        <PartyChips codes={members.map((member) => member.party)} value={party} onChange={setParty} label={`${chamber}: party`} />
      </div>
      {(text || party) && <p className="soft small" role="status">{listed.length ? `${listed.length} of ${members.length}` : "Nobody here matches."}</p>}
      <ul className="members">
        {listed.map((member) => (
          <li key={member.id} id={member.anchor}>
            <Link href={`/candidate/${member.id}`} prefetch={false}>
              {member.photo
                ? <img className="face" src={member.photo} alt="" loading="lazy" width={48} height={48} />
                : <span className="face none" aria-hidden="true">{initials(member.name)}</span>}
              <span>
                <b>{member.name}</b>
                <span className="soft small">
                  District {member.district} · <span className={`party p-${(member.party ?? "").toLowerCase()}`}>{(member.party ?? "").charAt(0) || "?"}</span>
                  {member.with_party !== null && ` · ${percent(member.with_party)} with party`}
                </span>
              </span>
            </Link>
            {member.race && <Link className="seatrace" href={`/race/${member.race}`} prefetch={false}>{member.year} election for this seat</Link>}
          </li>
        ))}
      </ul>
    </>
  );
}
