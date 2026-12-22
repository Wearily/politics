"use client";

import { useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { SavedBallot } from "../lib/ballot";
import { areaHits } from "../lib/find";
import type { Places } from "../lib/find";
import { loadPlaces } from "../lib/searchdata";
import { whereYouVote } from "../lib/where";

// "Where do you vote?", on the ballot page and in the quiz. Two boxes with the
// names browsers know, so a saved address fills both; the second also offers
// ZIP codes and cities from a list on this site as they are typed. Nothing is
// sent anywhere until the button is pressed.

export function WhereYouVote({ done, action }: { done: (ballot: SavedBallot) => void; action: string }) {
  const [street, setStreet] = useState("");
  const [area, setArea] = useState("");
  const [places, setPlaces] = useState<Places | null>(null);
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(-1);                       // which offer the arrow keys are on
  const [state, setState] = useState<"idle" | "looking" | "none" | "failed">("idle");
  const box = useRef<HTMLInputElement>(null);
  const id = useId();

  const load = () => { loadPlaces().then(setPlaces).catch(() => {}); };
  const offers = open && places ? areaHits(area, places) : [];
  const pick = (offer: string) => { setArea(offer); setOpen(false); setAt(-1); box.current?.focus(); };
  const ready = Boolean(street.trim() || area.trim());

  function onKey(event: KeyboardEvent) {
    if (!offers.length) return;
    if (event.key === "ArrowDown") { event.preventDefault(); setAt((at + 1) % offers.length); }
    else if (event.key === "ArrowUp") { event.preventDefault(); setAt((at <= 0 ? offers.length : at) - 1); }
    else if (event.key === "Enter" && at >= 0) { event.preventDefault(); pick(offers[at]); }
    else if (event.key === "Escape") { setOpen(false); setAt(-1); }
  }

  async function look() {
    setState("looking");
    try {
      const found = await whereYouVote(street.trim(), area.trim());
      if (found) done(found); else setState("none");
    } catch { setState("failed"); }
  }

  return (
    <form className="where" onSubmit={(event) => { event.preventDefault(); if (ready && state !== "looking") look(); }}>
      <div className="wherefields">
        <label>
          <span>Street address</span>
          <input id="street" name="address-line1" type="text" autoComplete="address-line1" value={street} placeholder="123 Main St"
                 onChange={(event) => { setStreet(event.target.value); setState("idle"); }} />
        </label>
        <div className="wherearea">
          <label htmlFor="where">ZIP code or city</label>
          <input id="where" ref={box} name="postal-code" type="text" autoComplete="postal-code" value={area} placeholder="48933 or Lansing"
                 role="combobox" aria-autocomplete="list" aria-expanded={offers.length > 0} aria-controls={`${id}list`}
                 aria-activedescendant={at >= 0 && offers[at] ? `${id}${at}` : undefined}
                 onFocus={load} onKeyDown={onKey} onBlur={() => { setOpen(false); setAt(-1); }}
                 onChange={(event) => { setArea(event.target.value); setOpen(true); setAt(-1); setState("idle"); }} />
          <ul id={`${id}list`} role="listbox" aria-label="ZIP codes and cities" hidden={!offers.length}>
            {offers.map((offer, index) => (
              <li key={offer} id={`${id}${index}`} role="option" aria-selected={index === at}
                  onPointerDown={(event) => { event.preventDefault(); }} onClick={() => pick(offer)}>{offer}</li>
            ))}
          </ul>
        </div>
      </div>
      <button type="submit" className="primary" aria-disabled={!ready || state === "looking"}>{state === "looking" ? "Looking…" : action}</button>
      <p className="soft small" aria-live="polite">
        {state === "none" ? "No match for that. Check the street and the ZIP code."
          : state === "failed" ? "The lookup did not load. Check your connection and try again."
          : "A ZIP code or city works alone, but only a street address is exact. The address goes to the Census Bureau to place it, and is not saved."}
      </p>
    </form>
  );
}
