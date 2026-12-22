"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { at } from "../lib/base";
import { onBallot } from "../lib/ballot";
import { MOST, differ, lines, pick } from "../lib/compare";
import type { Line } from "../lib/compare";
import type { Candidate, Race } from "../lib/data";
import { raceTitle } from "../lib/find";
import { initials } from "../lib/format";
import { match } from "../lib/match";
import { IMPORTANT, axisEstimate, coreQuestions, replay, withRaceIssues } from "../lib/quiz";
import type { Axis, Bank, Profile, RaceIssue } from "../lib/quiz";
import { load } from "../lib/store";
import { IssueIcon } from "./IssueIcon";

type Data = { race: Race; bank: Bank; people: Candidate[]; profile: Profile | null };
const FEW = 3;
const SURE = 0.3;              // how settled your own answer must be before it is drawn
const anchor = (axis: Axis, value: number) => axis.anchors[Math.round((Math.max(-1, Math.min(1, value)) + 1) * 2)];
const has = (person: Candidate) => Object.keys(person.positions ?? {}).length > 0;

// /compare?race=mi&who=342,50 : two or three people in one race, issue by issue.
export function Compare() {
  const [data, setData] = useState<Data | null>(null);
  const [failed, setFailed] = useState(false);
  const [who, setWho] = useState<number[]>([]);
  const [asked, setAll] = useState<boolean | null>(null);

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const id = query.get("race") ?? "";
    if (!/^[a-z0-9-]+$/.test(id)) { setFailed(true); return; }
    Promise.all(["/data/bank.json", `/data/race/${id}.json`].map((path) => fetch(at(path)).then((r) => { if (!r.ok) throw new Error(path); return r.json(); })))
      .then((files) => {
        const [base, race] = files as [Bank, Race & { issues?: RaceIssue[] }];
        const bank = withRaceIssues(base, race.issues);
        // The people on the latest ballot come first, then the rest of the field.
        const ballot = onBallot(race.candidates).people;
        const people = [...ballot, ...race.candidates.filter((person) => !ballot.includes(person))] as Candidate[];
        const saved = load(bank.version);
        const profile = saved.answers.length >= coreQuestions(bank).length
          ? replay(bank, saved.answers, Object.fromEntries(saved.important.map((topic) => [topic, IMPORTANT]))) : null;
        setWho(pick((query.get("who") ?? "").split(",").map(Number), people));
        setData({ race, bank, people, profile });
      }).catch(() => setFailed(true));
  }, []);

  const chosen = useMemo(() => who.flatMap((id) => data?.people.find((person) => person.id === id) ?? []), [who, data]);
  if (failed) return <><h1 className="h">Compare candidates</h1><p className="soft">Pick a race first, then choose who to compare. <Link href="/races">See the races</Link></p></>;
  if (!data) return <p className="soft" aria-busy="true">Loading…</p>;

  const choose = (id: number) => {
    const next = who.includes(id) ? who.filter((item) => item !== id) : [...who, id];
    if (next.length < 1 || next.length > MOST) return;
    setWho(next);
    window.history.replaceState(null, "", `?race=${data.race.id}&who=${next.join(",")}`);
  };
  const able = data.people.filter(has);
  const blank = data.people.length - able.length;
  const rows = lines(chosen.map((person) => person.positions ?? {}), data.bank.axes);
  const apart = rows.filter(differ);
  const all = asked ?? apart.length < FEW;      // with little to contrast, open on everything
  const shown = all ? rows : apart;
  const shared = rows.filter((row) => row.spread !== null).length;

  return (
    <>
      <p className="crumb"><Link href={`/race/${data.race.id}`}>{raceTitle(data.race.id)}</Link></p>
      <h1 className="h">Compare candidates</h1>
      <div className="chips field" role="group" aria-label={`Choose up to ${MOST}`}>
        {able.map((person) => (
          <button key={person.id} aria-pressed={who.includes(person.id)} disabled={!who.includes(person.id) && who.length >= MOST} onClick={() => choose(person.id)}>{person.name}</button>
        ))}
      </div>
      {blank > 0 && <p className="soft small">{blank} {blank === 1 ? "candidate has" : "candidates have"} no positions on file, so they are not listed.</p>}
      {chosen.length < 2 ? <p className="soft">{able.length < 2 ? "Fewer than two people in this race have positions on file yet." : "Choose one more person."}</p> : (
        <>
          <ul className="heads" style={{ gridTemplateColumns: `repeat(${chosen.length}, minmax(0, 1fr))` }}>
            {chosen.map((person) => {
              const result = data.profile ? match(data.profile, person.positions ?? {}, data.bank) : null;
              return (
                <li key={person.id}>
                  {person.photo ? <img className="face" src={`${person.photo}?width=160`} alt="" width={64} height={64} /> : <span className="face none" aria-hidden="true">{initials(person.name)}</span>}
                  <span>
                    <Link href={`/candidate/${person.id}`}>{person.name}</Link>
                    <span className={`small party p-${(person.party ?? "").toLowerCase()}`}>{person.party_name}</span>
                    {result?.score != null && <span className="small"><b>{Math.round(result.score * 100)}%</b> {result.limited ? "limited match" : "match"} with you</span>}
                  </span>
                </li>
              );
            })}
          </ul>
          <div className="chips field" role="group" aria-label="Which issues">
            <button aria-pressed={!all} onClick={() => setAll(false)}>Where they differ ({apart.length})</button>
            <button aria-pressed={all} onClick={() => setAll(true)}>Every issue ({rows.length})</button>
          </div>
          <p className="soft small">
            {shared} {shared === 1 ? "issue has" : "issues have"} a position on file for at least two of them.
            {data.race.positions_trial && " Trial run: not yet checked by a person."}
            {!data.profile && <> <Link href={`/quiz?race=${data.race.id}`}>Take the quiz</Link> to see yourself on each line.</>}
          </p>
          {shown.length === 0 && <p className="soft">No clear differences on the issues on file for them.</p>}
          <div className="comparelist">
            {shown.map((row) => <Issue key={row.axis.id} row={row} people={chosen} profile={data.profile} />)}
          </div>
        </>
      )}
    </>
  );
}

function Issue({ row, people, profile }: { row: Line; people: Candidate[]; profile: Profile | null }) {
  const { axis } = row;
  const mine = profile ? axisEstimate(profile, axis.id) : null;
  const you = mine && !mine.ignored && mine.certainty >= SURE ? mine.mean : null;
  return (
    <section className="compareissue">
      <h2><IssueIcon axis={axis.id} />{axis.name}</h2>
      <ul>
        {people.map((person, index) => {
          const position = row.at[index];
          return (
            <li key={person.id}>
              <span className="who small">{person.name}</span>
              <span className="rail" aria-hidden="true">
                {[0, 25, 50, 75, 100].map((tick) => <span className="tick" key={tick} style={{ left: `${tick}%` }} />)}
                {you !== null && <span className="youline" style={{ left: `${((you + 1) / 2) * 100}%` }} />}
                {position && <span className={`mark${position.kind === "stated" ? " rough" : ""}`} style={{ left: `${((position.value + 1) / 2) * 100}%` }} />}
              </span>
              <span className="small">{position ? <>{anchor(axis, position.value)} <span className="soft">({position.kind === "record" ? "votes and bills" : "what they say"})</span></> : <span className="soft">No position on file</span>}</span>
            </li>
          );
        })}
      </ul>
      {you !== null && <p className="soft small">You: {anchor(axis, you)}</p>}
    </section>
  );
}
