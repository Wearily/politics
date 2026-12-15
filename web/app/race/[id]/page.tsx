import Link from "next/link";
import { STATE_NAMES, longDate, race, races } from "../../../lib/data";
import type { Candidate, Race } from "../../../lib/data";

export function generateStaticParams() {
  return races().map((item) => ({ id: item.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }) {
  return { title: `${race((await params).id).name} · Poltics` };
}

const FIRST = 6;     // candidates shown before "show all"

// One line on how the winner is decided, from the race's rules.
function method(data: Race): string {
  const { primary_type, primary_method, general_method } = data.rules;
  if (primary_type === "top_four") return "All candidates run in one primary; the top four advance to a ranked-choice general.";
  if (primary_type === "top_two") return "All candidates run in one primary; the top two advance to the general.";
  if (general_method === "ranked_choice") return "Voters rank candidates; the lowest is dropped until one has a majority.";
  if (general_method === "majority_runoff") return "A candidate needs a majority; if nobody gets one, the top two go to a runoff.";
  if (primary_method === "majority_runoff") return "Party primaries go to a runoff if nobody clears the threshold; most votes wins the general.";
  return "Party primaries, then a general won by whoever gets the most votes.";
}

const money = (amount: number | null) =>
  amount === null ? "Not reported"
    : amount >= 1e6 ? `$${(amount / 1e6).toFixed(1)} million`
    : amount >= 1e3 ? `$${Math.round(amount / 1e3)},000` : `$${amount}`;

export default async function RacePage({ params }: { params: Promise<{ id: string }> }) {
  const data = race((await params).id);
  const first = data.candidates.slice(0, FIRST), rest = data.candidates.slice(FIRST);
  return (
    <main className="page">
      <Link className="wordmark" href="/">Poltics</Link>
      <p className="crumb"><Link href="/races">All races</Link></p>
      <h1 className="h">{STATE_NAMES[data.state]} Senate{data.special && " (special election)"}</h1>
      <dl className="facts">
        <div><dt>General election</dt><dd>{longDate(data.dates.general)}</dd></div>
        <div><dt>Primary</dt><dd>{longDate(data.dates.primary)}</dd></div>
        {data.dates.primary_runoff && <div><dt>Primary runoff, if needed</dt><dd>{longDate(data.dates.primary_runoff)}</dd></div>}
        {data.dates.general_runoff && <div><dt>General runoff, if needed</dt><dd>{longDate(data.dates.general_runoff)}</dd></div>}
      </dl>
      <p className="soft small">{method(data)}{!data.rules.verified && " (Rule not yet checked against the state’s election office.)"}</p>

      <div className="notice">
        <h3>How you match</h3>
        <p className="soft small">Not available yet. Candidates’ positions are still being worked out.</p>
        <p className="small" style={{ marginTop: "0.4rem" }}><Link href="/quiz">Take the quiz now</Link> so your side is ready.</p>
      </div>

      <h2 className="sub">{data.candidates.length} candidates</h2>
      <ul className="cards">{first.map((person) => <Card key={person.id} person={person} />)}</ul>
      {rest.length > 0 && (
        <details className="more">
          <summary>Show {rest.length} more</summary>
          <ul className="cards">{rest.map((person) => <Card key={person.id} person={person} />)}</ul>
        </details>
      )}
      <p className="soft small" style={{ marginTop: "1.5rem" }}>
        Listed: everyone who registered with the Federal Election Commission for this seat and raised or spent at least $5,000,
        ordered by money raised. Who appeared on a ballot, and the results, are not loaded yet.
      </p>
    </main>
  );
}

function Card({ person }: { person: Candidate }) {
  const initials = person.name.split(/\s+/).map((part) => part[0]).filter((c) => /[A-Z]/.test(c ?? "")).slice(0, 2).join("");
  const office = person.office;
  return (
    <li className="card">
      {person.photo
        ? <img className="face" src={`${person.photo}?width=160`} alt="" loading="lazy" width={64} height={64} />
        : <span className="face none" aria-hidden="true">{initials}</span>}
      <div>
        <h3>{person.name}</h3>
        <p className="partyline">
          <span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.party_name}</span>
          {person.incumbent && <span className="tag">Incumbent</span>}
        </p>
        <p className="soft small">
          {office ? `${office.title}, ${office.state}, ${office.from}–${office.to ?? "now"}` : "Has not served in Congress"}
        </p>
        <p className="soft small">
          {person.votes_on_record > 0 ? `${person.votes_on_record.toLocaleString("en-US")} votes on record` : office ? "No votes loaded (served before 2013)" : "No voting record"}
          {" · "}Raised {money(person.raised)}
        </p>
        {person.photo && <p className="credit"><a href={person.photo}>Photo: Wikimedia Commons</a></p>}
      </div>
    </li>
  );
}
