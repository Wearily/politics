"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { at } from "../lib/base";
import { ballotFor, loadBallot, onBallot, saveBallot, won } from "../lib/ballot";
import type { SavedBallot } from "../lib/ballot";
import type { Race, RaceSummary } from "../lib/data";
import { cityHits, looksLikeAddress, raceTitle } from "../lib/find";
import type { Places } from "../lib/find";
import { initials, longDate } from "../lib/format";
import { place } from "../lib/locate";
import { match } from "../lib/match";
import { IMPORTANT, coreQuestions, replay, withRaceIssues } from "../lib/quiz";
import type { Bank, RaceIssue } from "../lib/quiz";
import { load } from "../lib/store";

const SHOWN = 4;        // people listed under a race before "and 3 more"
const json = (path: string) => fetch(at(path)).then((r) => { if (!r.ok) throw new Error(path); return r.json(); });

export function Ballot() {
  const [saved, setSaved] = useState<SavedBallot | null | "loading">("loading");
  useEffect(() => setSaved(loadBallot()), []);
  if (saved === "loading") return null;
  const keep = (ballot: SavedBallot | null) => { saveBallot(ballot); setSaved(ballot); };
  return saved ? <Races saved={saved} change={() => keep(null)} /> : <Ask done={keep} />;
}

function Ask({ done }: { done: (ballot: SavedBallot) => void }) {
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "looking" | "none">("idle");

  async function look() {
    setState("looking");
    try {
      const [{ races }, places]: [{ races: RaceSummary[] }, Places] = await Promise.all([json("/data/races.json"), json("/maps/places.json")]);
      const house = races.filter((race) => race.office === "house").map((race) => race.id);
      let race: string | null = null, upper: string | null = null, lower: string | null = null, exact = false;
      if (looksLikeAddress(text)) {
        const found = await place(text, house, places);
        race = found.race; upper = found.spot?.upper ?? null; lower = found.spot?.lower ?? null; exact = Boolean(found.spot);
      } else {
        const zip = text.trim().match(/^(\d{5})(-\d{4})?$/)?.[1];
        race = zip ? places.zips[zip] ?? null : cityHits(text, places, 1)[0]?.href.replace("/race/", "") ?? null;
      }
      if (!race) return setState("none");
      const legislature = upper || lower ? await json(`/data/legislature/${race.split("-")[0]}.json`).catch(() => null) : null;
      done({ races: ballotFor(race, races, legislature, { upper, lower }), exact });
    } catch { setState("none"); }
  }

  return (
    <form className="search askballot" onSubmit={(event) => { event.preventDefault(); if (text.trim()) look(); }}>
      <label htmlFor="where">Where do you vote?</label>
      <div className="searchrow">
        <input id="where" type="text" value={text} autoComplete="street-address" placeholder="Street address, city, state"
               onChange={(event) => { setText(event.target.value); setState("idle"); }} />
        <button type="submit" className="primary" disabled={state === "looking"}>{state === "looking" ? "Looking…" : "Show my ballot"}</button>
      </div>
      <p className="soft small" aria-live="polite">
        {state === "none" ? "No match for that. Try the full address with the city, state and ZIP code."
          : "A ZIP code or city works too, but only a street address is exact. It is sent to the Census Bureau to place it, and is not saved."}
      </p>
    </form>
  );
}

type Loaded = { races: Race[]; bank: Bank };

function Races({ saved, change }: { saved: SavedBallot; change: () => void }) {
  const [data, setData] = useState<Loaded | null>(null);
  useEffect(() => {
    Promise.all([json("/data/bank.json"), ...saved.races.map((id) => json(`/data/race/${id}.json`).catch(() => null))])
      .then(([bank, ...races]) => setData({ bank, races: races.filter(Boolean) }))
      .catch(() => setData(null));
  }, [saved]);
  if (!data) return <p className="soft" aria-busy="true">Loading your races…</p>;
  const quiz = load(data.bank.version);
  const ready = quiz.answers.length >= coreQuestions(data.bank).length;
  const local = data.races.some((race) => race.office?.startsWith("state-"));
  return (
    <>
      <p className="soft small ballothead">
        {data.races.length} {data.races.length === 1 ? "race" : "races"} on this site for where you vote.{" "}
        {!saved.exact && "Placed by the center of your ZIP code or city, so the House district may be off. "}
        <button type="button" className="textlink" onClick={change}>{saved.exact ? "Change address" : "Use a street address"}</button>
      </p>
      {!ready && (
        <div className="notice">
          <h3>See who is closest to you</h3>
          <p className="soft small">Answer 13 questions and your match shows next to each name.</p>
          <div className="actions" style={{ margin: "0.75rem 0 0" }}><Link className="primary" href="/quiz">Take the quiz</Link></div>
        </div>
      )}
      <ul className="ballot">
        {data.races.map((race) => <Contest key={race.id} race={race} bank={data.bank} quiz={ready ? quiz : null} />)}
      </ul>
      {ready && <p className="soft small">No match number means too little is on file for that person yet. Positions are a trial run, not yet checked by a person.</p>}
      <p className="soft small">Not the full ballot: judges, local offices and ballot measures are not on this site{local ? "" : ", and state legislature races are missing here"}. Your state or county election office has the official one.</p>
    </>
  );
}

function Contest({ race, bank, quiz }: { race: Race; bank: Bank; quiz: ReturnType<typeof load> | null }) {
  const { people, round } = onBallot(race.candidates);
  const local = withRaceIssues(bank, (race as { issues?: RaceIssue[] }).issues);
  const profile = quiz ? replay(local, quiz.answers, Object.fromEntries(quiz.important.map((topic) => [topic, IMPORTANT]))) : null;
  const rows = people.map((person) => {
    const positions = person.positions ?? {};
    return { person, result: profile && Object.keys(positions).length ? match(profile, positions, local) : null };
  });
  const comparable = people.filter((person) => Object.keys(person.positions ?? {}).length > 0).length > 1;
  const shown = rows.slice(0, SHOWN);
  return (
    <li>
      <h2><Link href={`/race/${race.id}`}>{raceTitle(race.id)}</Link></h2>
      <p className="soft small">{[race.dates.general && `${race.held ? "Held" : "Votes"} ${longDate(race.dates.general)}`,
        !round && "general election ballot not known yet"].filter(Boolean).join(" · ")}</p>
      <ul>
        {shown.map(({ person, result }) => (
          <li key={person.id}>
            {person.photo ? <img className="face" src={`${person.photo}?width=96`} alt="" loading="lazy" width={40} height={40} />
              : <span className="face none" aria-hidden="true">{initials(person.name)}</span>}
            <span>
              <Link href={`/candidate/${person.id}`}>{person.name}</Link>
              <span className="small"><span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.party_name}</span>{won(person) && <span className="tag">Won</span>}</span>
            </span>
            {result && result.score !== null && <b>{Math.round(result.score * 100)}%<span className="soft small"> {result.limited ? "limited match" : "match"}</span></b>}
          </li>
        ))}
      </ul>
      {rows.length > SHOWN && <p className="small"><Link href={`/race/${race.id}`}>And {rows.length - SHOWN} more</Link></p>}
      {comparable && <p className="small"><Link href={`/compare?race=${race.id}`}>Compare side by side</Link></p>}
    </li>
  );
}
