"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { MouseEvent, ReactNode } from "react";

// A chamber's map with the chosen district's people and election beside it.
// The map itself is drawn on the server and passed in; without script its
// links go to the same people in the list below.

export type SeatPerson = { id: number; name: string; party: string | null; party_name: string; photo: string | null; initials: string };
export type SeatElection = { id: string; label: string; winners: { name: string; party: string | null }[] };
export type SeatInfo = { anchor: string; name: string; members: SeatPerson[]; elections: SeatElection[] };

export function SeatMap({ seats, children, below }: { seats: SeatInfo[]; children: ReactNode; below?: ReactNode }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const seat = seats.find((item) => item.anchor === chosen);

  // A link to one district (from its race, say) opens the map on it.
  useEffect(() => {
    const open = () => {
      const anchor = window.location.hash.slice(1);
      if (!seats.some((item) => item.anchor === anchor)) return;
      setChosen(anchor);
      box.current?.scrollIntoView({ block: "start" });
    };
    open();
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, [seats]);

  useEffect(() => {
    const link = chosen && box.current?.querySelector(`a[href="#${chosen}"]`);
    if (!link) return;
    link.setAttribute("aria-current", "true");
    return () => link.removeAttribute("aria-current");
  }, [chosen]);

  const pick = (event: MouseEvent) => {
    const link = (event.target as Element).closest('a[href^="#seat-"]');
    if (!link || event.metaKey || event.ctrlKey) return;
    event.preventDefault();
    const anchor = link.getAttribute("href")!.slice(1);
    setChosen(anchor);
    history.replaceState(history.state, "", `#${anchor}`);
    requestAnimationFrame(() => panel.current?.scrollIntoView({ block: "nearest" }));
  };

  return (
    <div className="mapsplit seatmap" ref={box}>
      <div onClick={pick}>{children}</div>
      <div>
        <section className="seatpanel" aria-live="polite" ref={panel}>
          {!seat ? <p className="soft">Tap a district to see who represents it.</p> : (
            <>
              <h3>{seat.name}</h3>
              {seat.members.length === 0 && <p className="soft small">No current member on file.</p>}
              <ul className="members">
                {seat.members.map((member) => (
                  <li key={member.id}>
                    <Link href={`/candidate/${member.id}`}>
                      {member.photo ? <img className="face" src={member.photo} alt="" width={48} height={48} /> : <span className="face none" aria-hidden="true">{member.initials}</span>}
                      <span><b>{member.name}</b><span className={`small party p-${(member.party ?? "").toLowerCase()}`}>{member.party_name}</span></span>
                    </Link>
                  </li>
                ))}
              </ul>
              {seat.elections.map((race) => (
                <p key={race.id} className="small">
                  <Link href={`/race/${race.id}`}>{race.label}</Link>
                  {race.winners.length > 0 && <> · won by {race.winners.map((person, index) => (
                    <span key={person.name}>{index > 0 && ", "}<span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.name}</span></span>
                  ))}</>}
                </p>
              ))}
            </>
          )}
        </section>
        {below}
      </div>
    </div>
  );
}
