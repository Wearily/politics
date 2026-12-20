import Link from "next/link";
import { candidate, initials, legislature, legislatures, longDate, money, races, race, seatName, years, STATE_NAMES } from "../../../lib/data";
import type { Vote } from "../../../lib/data";
import { SectionNav } from "../../../components/SectionNav";
import { Money } from "../../../components/Money";
import { Stands } from "../../../components/Stands";
import { YouAndThem } from "../../../components/YouAndThem";
import type { Positions } from "../../../lib/match";
import { TopBar } from "../../../components/TopBar";

export function generateStaticParams() {
  const ids = new Set(races().flatMap((item) => race(item.id).candidates.map((person) => String(person.id))));
  for (const item of legislatures()) for (const chamber of legislature(item.state).chambers) for (const member of chamber.members) ids.add(String(member.id));
  return [...ids].map((id) => ({ id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }) {
  return { title: `${candidate((await params).id).name} · Politics` };
}

const PARTY_PLURAL: Record<string, string> = { DEM: "Democrats", REP: "Republicans", IND: "Independents" };
const VOTE_KIND: Record<string, string> = { passage: "Vote to pass", cloture: "Vote to end debate", amendment: "Vote on an amendment" };
const SHOWN = 5;
const percent = (share: number) => `${Math.round(share * 100)}%`;

export default async function CandidatePage({ params }: { params: Promise<{ id: string }> }) {
  const person = candidate((await params).id);
  const record = person.record;
  const lead = person.race;
  const seat = person.seat ?? null;
  const others = lead ? race(lead.id).candidates.filter((other) => other.id !== person.id && !other.withdrew).slice(0, 8) : [];
  const stateVotes = record?.recent.some((vote) => vote.chamber !== "Senate" && vote.chamber !== "House") ?? false;
  const parts = [
    ...(lead ? [{ id: "match", label: "Match" }, { id: "positions", label: "Positions" }, { id: "money", label: "Money" }] : []),
    { id: "votes", label: "Votes" },
    ...(person.sponsored ? [{ id: "bills", label: "Bills" }] : []),
  ];
  return (
    <main className="page">
      <TopBar />
      <p className="crumb">
        {(person.races ?? []).map((item) => (
          <Link key={item.id} href={`/race/${item.id}`}>{seatName(item)}{item.special && " (special)"}{item.cycle ? ` ${item.cycle}` : ""}</Link>
        ))}
        {seat && <Link href={`/legislature/${seat.state.toLowerCase()}`}>{STATE_NAMES[seat.state]} Legislature</Link>}
      </p>
      <header className="who">
        {person.photo
          ? <img className="face big" src={`${person.photo}?width=240`} alt="" width={96} height={96} />
          : <span className="face big none" aria-hidden="true">{initials(person.name)}</span>}
        <div>
          <h1 className="h">{person.name}</h1>
          <p className="partyline">
            <span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.party_name}</span>
            {person.incumbent && lead && <span className="tag">Incumbent</span>}
            {seat && <span className="tag">{seat.chamber_name}, District {seat.district}</span>}
          </p>
        </div>
      </header>

      <dl className="facts">
        {person.offices.map((office) => (
          <div key={office.title + office.state}><dt>{office.title}, {office.state}</dt><dd>{years(office)}</dd></div>
        ))}
        {person.offices.length === 0 && <div><dt>Elected office</dt><dd>None on file</dd></div>}
        {person.role && person.offices.length === 0 && <div><dt>Known as</dt><dd>{person.role}</dd></div>}
        {(person.work?.length ?? 0) > 0 && <div><dt>Work</dt><dd>{person.work!.map((job, i) => (i ? job : job.charAt(0).toUpperCase() + job.slice(1))).join(", ")}</dd></div>}
        {person.reached && (
          <div>
            <dt>{lead?.cycle ?? 2026} result</dt>
            <dd>
              {person.reached.outcome === "won" ? "Won" : person.reached.outcome === "advanced" ? "Won the" : "Lost the"}
              {person.reached.outcome !== "won" && ` ${person.reached.stage.replace("_", " ").replace("general", "general election").replace("election runoff", "runoff")}`}
              {person.reached.share !== null && `, ${(person.reached.share * 100).toFixed(1)}%`}
            </dd>
          </div>
        )}
        {person.age != null && <div><dt>Age</dt><dd>{person.age}</dd></div>}
        {lead && lead.office !== "governor" && <div><dt>Raised for this race</dt><dd>{money(person.raised)}</dd></div>}
        {person.website && <div><dt>Website</dt><dd><a href={person.website}>{new URL(person.website).hostname.replace(/^www\./, "")}</a></dd></div>}
      </dl>
      {person.photo && <p className="credit"><a href={person.photo}>Photo: {person.photo.includes("wikimedia.org") ? "Wikimedia Commons" : new URL(person.photo).hostname.replace(/^www\./, "")}</a></p>}

      <SectionNav items={parts} />

      {lead && (
        <>
          <div className="part" id="match"><YouAndThem name={person.name} raceId={lead.id} positions={person.positions as Positions} /></div>

          <div className="part" id="positions"><Stands stands={person.stands} trial={race(lead.id).positions_trial ?? false}
            local={(person.races ?? [lead]).flatMap((item) => (race(item.id).issues ?? []).map((issue) => issue.axis))} /></div>

          <div className="part" id="money"><Money data={person.money} stateOffice={lead.office === "governor"} campaign={`${seatName(lead)}${lead.cycle ? ` ${lead.cycle}` : ""}`} /></div>
        </>
      )}
      {!lead && record && <p className="soft small" style={{ marginTop: "1rem" }}>State votes are shown as cast. They are not yet read into positions, so there is no match score here.</p>}

      <h2 className="sub part" id="votes">Voting record</h2>
      {!record && <p className="soft" style={{ marginTop: "0.75rem" }}>{seat ? "This state’s votes are not loaded yet." : person.offices.length ? "No votes loaded. Votes are loaded from 2013 on." : "No voting record on file."}</p>}
      {record && (
        <>
          <div className="stats">
            <div><b>{record.votes.toLocaleString("en-US")}</b><span>votes, {record.from.slice(0, 4)}–{record.to.slice(0, 4)}</span></div>
            {record.with_party !== null && <div><b>{percent(record.with_party)}</b><span>with most of their party</span></div>}
            <div><b>{percent(record.missed)}</b><span>missed</span></div>
          </div>
          <VoteList title="Latest breaks from party" votes={record.breaks} empty="None on record." />
          <VoteList title="Latest votes on bills" votes={record.recent} empty="None on record." />
          <p className="soft small" style={{ marginTop: "1.5rem" }}>
            {stateVotes && "State votes come from the legislature’s journals by way of Open States; state bills have no official summary, so the bill is linked. "}
            {(!stateVotes || lead) && <>Votes in Congress come from Voteview and the House and Senate clerks; “AI summary” is an AI reader’s part-by-part account of a bill, written from the Congressional Research Service’s official summary and listing what else is packed in; it can miss detail, so the bill is linked. Bills it has not read yet show the opening of the official summary instead.
            “With their party” counts votes where the member sided with most of their own party.</>}
            {stateVotes && !lead && "“With their party” counts votes where the member sided with most of their own party."}
          </p>
        </>
      )}

      {person.sponsored && (
        <section className="part" id="bills">
          <h2 className="sub">Bills they introduced</h2>
          <p className="soft small">{person.sponsored.count.toLocaleString("en-US")} this session as lead sponsor. Newest first.</p>
          <ul className="billlist">
            {person.sponsored.bills.map((bill) => (
              <li key={bill.bill}>
                {bill.url ? <a href={bill.url}>{bill.bill}</a> : <b>{bill.bill}</b>}
                <span>{bill.title}</span>
                <span className="soft small">{longDate(bill.date)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {others.length > 0 && lead && (
        <nav className="others" aria-label="Others in this race">
          <h2 className="sub">Others in this race</h2>
          <ul>
            {others.map((other) => (
              <li key={other.id}>
                <Link href={`/candidate/${other.id}`}>
                  {other.name} <span className={`party p-${(other.party ?? "").toLowerCase()}`}>{(other.party ?? "").charAt(0)}</span>
                </Link>
              </li>
            ))}
          </ul>
          <p className="small"><Link href={`/race/${lead.id}`}>The whole race</Link></p>
        </nav>
      )}
    </main>
  );
}

function VoteList({ title, votes, empty }: { title: string; votes: Vote[]; empty: string }) {
  return (
    <section>
      <h3 className="listhead">{title}</h3>
      {votes.length === 0 && <p className="soft small">{empty}</p>}
      <ul className="votes">{votes.slice(0, SHOWN).map((vote, index) => <VoteRow key={index} vote={vote} />)}</ul>
      {votes.length > SHOWN && (
        <details className="more">
          <summary>Show {votes.length - SHOWN} more</summary>
          <ul className="votes">{votes.slice(SHOWN).map((vote, index) => <VoteRow key={index} vote={vote} />)}</ul>
        </details>
      )}
    </section>
  );
}

function VoteRow({ vote }: { vote: Vote }) {
  const yes = vote.vote === "yea";
  return (
    <li>
      <details>
        <summary>
          <span className={`mark2 ${yes ? "yes" : "no"}`} aria-hidden="true">{yes ? "✓" : "✕"}</span>
          <span>
            <span className="votetitle">{vote.amendment?.purpose ?? vote.title ?? vote.question}</span>
            <span className="soft small votemeta">
              Voted {yes ? "yes" : "no"} · {longDate(vote.date)}
              {vote.broke_with_party && <span className="tag">Broke with party</span>}
              {vote.amendment?.own && <span className="tag">Their amendment</span>}
            </span>
          </span>
        </summary>
        <div className="context">
          <p className="small"><b>{VOTE_KIND[vote.type] ?? "Vote"}</b>{vote.question && vote.chamber !== "Senate" && vote.chamber !== "House" && ` · ${vote.question}`}{vote.bill && ` · ${vote.bill}`}{vote.area && ` · ${vote.area}`}</p>
          {vote.amendment && (
            <p className="small">
              <span className="soft">Amendment{vote.amendment.label && ` (${vote.amendment.label})`}: </span>
              {vote.amendment.purpose ?? "No statement of purpose on file."}
              {vote.amendment.sponsor && <span className="soft"> Offered by {vote.amendment.sponsor}.</span>}
            </p>
          )}
          {vote.amendment && vote.title && <p className="small"><span className="soft">To the bill: </span>{vote.title}</p>}
          {vote.type === "amendment" && !vote.amendment && <p className="small soft">What this amendment did is not on file.</p>}
          {vote.plain ? (
            <div className="billsum small">
              <p><span className="soft">What {vote.type === "amendment" ? "the whole bill" : "it"} does </span><span className="tag ai">AI summary</span></p>
              {vote.plain.kind === "package" && <p className="soft">A package of unrelated measures in one vote, so a yes or no says little about any single part.</p>}
              {vote.plain.kind === "not_policy" && <p className="soft">Takes no side on a policy question (a naming, a commemoration or a procedure).</p>}
              {vote.plain.partial && <p className="soft">A very long bill: these are its largest parts as far as the reader got, not all of it.</p>}
              <ul>{vote.plain.does.map((line) => <li key={line}>{line}</li>)}</ul>
              {vote.plain.also.length > 0 && (
                <>
                  <p className="soft">Also in the bill, apart from its main purpose:</p>
                  <ul>{vote.plain.also.map((line) => <li key={line}>{line}</li>)}</ul>
                </>
              )}
            </div>
          ) : vote.summary
            ? <p className="small"><span className="soft">Official summary{vote.type === "amendment" && " of the whole bill"}: </span>{vote.summary}</p>
            : <p className="small soft">{vote.chamber === "Senate" || vote.chamber === "House" ? "No official summary for this measure." : "State bills have no official summary. The title above is the legislature’s own description; the bill is linked below."}</p>}
          <p className="small">
            <span className="soft">{vote.chamber} result: </span>{vote.result ?? "not recorded"}
            {vote.yeas !== null && vote.nays !== null && `, ${vote.yeas} yes to ${vote.nays} no`}
          </p>
          {vote.split && (
            <p className="small soft">
              {Object.entries(vote.split).map(([party, count]) => `${PARTY_PLURAL[party] ?? party} ${count.yea}–${count.nay}`).join(" · ")}
            </p>
          )}
          <p className="small links">
            {vote.source && <a href={vote.source}>Roll call</a>}
            {vote.bill_source && <a href={vote.bill_source}>Bill</a>}
          </p>
        </div>
      </details>
    </li>
  );
}
