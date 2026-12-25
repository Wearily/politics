import Link from "../../../components/Go";
import { Face } from "../../../components/Face";
import { candidate, peopleListed, legislature, legislatures, longDate, money, races, race, seatName, stateRaces, years, STATE_NAMES } from "../../../lib/data";
import { iconFile } from "../../../lib/icon";
import { noVotes, photoCredit } from "../../../lib/places";
import { TabIcon } from "../../../components/TabIcon";
import { VoteList } from "../../../components/Votes";
import { SectionNav } from "../../../components/SectionNav";
import { Money } from "../../../components/Money";
import { Stands } from "../../../components/Stands";
import { YouAndThem } from "../../../components/YouAndThem";
import type { Positions } from "../../../lib/match";
import { SignedAndVetoed } from "../../../components/SignedAndVetoed";
import { TopBar } from "../../../components/TopBar";

export function generateStaticParams() {
  const ids = new Set([...races(), ...stateRaces()].flatMap((item) => race(item.id).candidates.map((person) => String(person.id))));
  for (const item of races()) if (item.holder) ids.add(String(item.holder.id));
  for (const item of legislatures()) for (const chamber of legislature(item.state).chambers) for (const member of chamber.members) ids.add(String(member.id));
  for (const id of peopleListed()) ids.add(id);      // members of Congress whose seat is not up in a year covered here
  return [...ids].map((id) => ({ id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }) {
  return { title: `${candidate((await params).id).name} · Politics` };
}

const percent = (share: number) => `${Math.round(share * 100)}%`;

export default async function CandidatePage({ params }: { params: Promise<{ id: string }> }) {
  const person = candidate((await params).id);
  const record = person.record;
  const lead = person.race;
  const seat = person.seat ?? null;
  const others = lead ? race(lead.id).candidates.filter((other) => other.id !== person.id && !other.withdrew).slice(0, 8) : [];
  const stateVotes = record?.recent.some((vote) => vote.chamber !== "Senate" && vote.chamber !== "House") ?? false;
  const hasStands = person.stands.length > 0;
  // What is not on file is said once, in one short box, instead of an empty section each.
  const missing = [
    ...(lead && !hasStands ? ["Positions: none read for this candidate yet. They are worked out from votes, bills and the candidate’s own words."] : []),
    ...(lead && !person.money ? [lead.office === "governor" ? "Money: filed with the state, not the Federal Election Commission, and not shown yet." : "Money: no reports on file."] : []),
    ...(!record && !person.desk ? [seat ? "Votes: this state’s votes are not loaded yet." : `${noVotes(person.offices[0] ?? null)}.`] : []),
  ];
  const parts = [
    ...(hasStands ? [{ id: "match", label: "Match" }, { id: "positions", label: "Positions" }] : []),
    ...(lead && person.money ? [{ id: "money", label: "Money" }] : []),
    ...(record ? [{ id: "votes", label: "Votes" }] : []),
    ...(person.desk ? [{ id: "desk", label: "Signed and vetoed" }] : []),
    ...(person.sponsored ? [{ id: "bills", label: "Bills" }] : []),
  ];
  return (
    <main className="page wide person">
      <TopBar />
      <p className="crumb">
        {(person.races ?? []).map((item) => (
          <Link key={item.id} href={`/race/${item.id}`}>{seatName(item)}{item.special && " (special)"}{item.cycle ? ` ${item.cycle}` : ""}</Link>
        ))}
        {seat && <Link href={`/legislature/${seat.state.toLowerCase()}`}>{STATE_NAMES[seat.state]} Legislature</Link>}
      </p>
      {person.photo?.includes("commons.wikimedia.org") && <link rel="preconnect" href="https://thumb.wikimedia.org" />}
      {person.photo && <TabIcon photo={iconFile(person.photo)!} />}
      <header className="who">
        <Face photo={person.photo} name={person.name} size={96} big />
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
          <div key={office.title + office.state}><dt>{office.title}{office.state !== "US" && `, ${office.state}`}</dt><dd>{years(office)}</dd></div>
        ))}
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
        {person.next_up && <div><dt>Seat next up</dt><dd>{person.next_up}</dd></div>}
        {person.age != null && <div><dt>Age</dt><dd>{person.age}</dd></div>}
        {lead && lead.office !== "governor" && <div><dt>Raised for this race</dt><dd>{money(person.raised)}</dd></div>}
        {person.website && <div><dt>Website</dt><dd><a href={person.website}>{new URL(person.website).hostname.replace(/^www\./, "")}</a></dd></div>}
        {(person.committees?.length ?? 0) > 0 && (
          <div>
            <dt>Committees</dt>
            <dd>
              {person.committees!.map((seat, i) => (
                <span key={seat.name}>{i > 0 && "; "}{seat.url ? <a href={seat.url}>{seat.name}</a> : seat.name}{seat.role && ` (${seat.role.toLowerCase()})`}</span>
              ))}
            </dd>
          </div>
        )}
      </dl>
      {person.photo && <p className="credit"><a href={person.photo}>Photo: {photoCredit(person.photo)}</a></p>}

      {parts.length > 1 && <SectionNav items={parts} />}
      {missing.length > 0 && (
        <div className="notice missing">
          <h2>Not on file yet</h2>
          <ul className="soft small">{missing.map((line) => <li key={line}>{line}</li>)}</ul>
        </div>
      )}

      {hasStands && (
        <>
          <div className="part narrow" id="match"><YouAndThem name={person.name} raceId={lead?.id} positions={person.positions as Positions} /></div>
          <div className="part" id="positions"><Stands person={person.id} stands={person.stands} trial={lead ? race(lead.id).positions_trial ?? false : false}
            local={(person.races ?? []).flatMap((item) => (race(item.id).issues ?? []).map((issue) => issue.axis))} /></div>
        </>
      )}

      <div className={[lead && person.money, record, person.desk, person.sponsored].filter(Boolean).length > 1 ? "pair" : "narrow"}>
      {lead && person.money && (
        <div className="part" id="money"><Money data={person.money} stateOffice={lead.office === "governor"} campaign={`${seatName(lead)}${lead.cycle ? ` ${lead.cycle}` : ""}`} /></div>
      )}
      {record && (
      <div>
      {seat && !lead && !hasStands && <p className="soft small" style={{ marginTop: "1rem" }}>State votes are shown as cast. This state’s bills have not been read into positions yet, so there is no match score here.</p>}

      <h2 className="sub part" id="votes">Voting record</h2>
        <>
          <div className="stats">
            <div><b>{record.votes.toLocaleString("en-US")}</b><span>votes, {record.from.slice(0, 4)}–{record.to.slice(0, 4)}</span></div>
            {record.with_party !== null && <div><b>{percent(record.with_party)}</b><span>with most of their party</span></div>}
            {record.missed && <div><b>{percent(record.missed.share)}</b><span>missed ({percent(record.missed.typical)} is typical)</span></div>}
          </div>
          {(record.explained?.length ?? 0) > 0 && (
            <VoteList title="Contested votes, explained" votes={record.explained!.slice(0, 5)} total={record.explained!.length} person={person.id} list="explained" empty="" />
          )}
          <VoteList title="Latest breaks from party" votes={record.breaks.slice(0, 5)} total={record.breaks.length} person={person.id} list="breaks" empty="None on record." />
          <VoteList title="Latest votes on bills" votes={record.recent.slice(0, 5)} total={record.recent.length} person={person.id} list="recent" empty="None on record." />
          <p className="soft small" style={{ marginTop: "1.5rem" }}>
            {stateVotes && "State votes come from the legislature’s journals by way of Open States; state bills have no official summary, so the bill is linked. "}
            {(!stateVotes || lead) && <>Votes in Congress come from Voteview and the House and Senate clerks; “AI summary” is an AI reader’s part-by-part account of a bill, written from the Congressional Research Service’s official summary and listing what else is packed in; it can miss detail, so the bill is linked. Bills it has not read yet show the opening of the official summary instead.
            “With their party” counts votes where the member sided with most of their own party.</>}
            {stateVotes && !lead && "“With their party” counts votes where the member sided with most of their own party."}
          </p>
        </>
      </div>
      )}

      {person.desk && <SignedAndVetoed desk={person.desk} />}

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
      </div>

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
