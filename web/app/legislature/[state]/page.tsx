import Link from "next/link";
import { initials, legislature, legislatures, races } from "../../../lib/data";
import type { Member, SeatRace } from "../../../lib/data";
import { Chambers } from "../../../components/Chambers";
import { TopBar } from "../../../components/TopBar";

export function generateStaticParams() {
  return legislatures().map((item) => ({ state: item.state.toLowerCase() }));
}

export async function generateMetadata({ params }: { params: Promise<{ state: string }> }) {
  return { title: `${legislature((await params).state).name} · Politics` };
}

const PARTY_ORDER = ["DEM", "REP"];
const percent = (share: number) => `${Math.round(share * 100)}%`;

export default async function LegislaturePage({ params }: { params: Promise<{ state: string }> }) {
  const data = legislature((await params).state);
  const code = data.state.toLowerCase();
  const others = races().filter((item) => item.state === data.state && (item.office ?? "senate") !== "house").slice(0, 3);
  return (
    <main className="page wide">
      <TopBar />
      <Chambers current="legislatures" />
      <p className="crumb"><Link href="/legislatures">State legislatures</Link></p>
      <h1 className="h">{data.name}</h1>
      <p className="summary">
        {data.chambers.reduce((sum, chamber) => sum + chamber.members.length, 0)} members
        {data.session && data.roll_calls > 0 && ` · ${data.session} session · ${data.bills.toLocaleString("en-US")} bills · ${data.roll_calls.toLocaleString("en-US")} recorded votes`}
      </p>
      {data.roll_calls === 0
        ? <p className="soft small">Members only so far. Votes and bills are being added one state at a time.</p>
        : data.complete === false && <p className="soft small">Still loading: not every bill and vote of the session is in yet.</p>}
      <nav className="chips" aria-label="On this page">
        {data.chambers.map((chamber) => <a key={chamber.key} href={`#${chamber.key}`}>{chamber.name}</a>)}
        {others.map((item) => <Link key={item.id} href={`/race/${item.id}`}>{item.name}</Link>)}
        {races().some((item) => item.office === "house" && item.state === data.state) && <Link href={`/house/${code}`}>U.S. House districts</Link>}
      </nav>

      {data.chambers.map((chamber) => {
        const counts = new Map<string, { name: string; seats: number }>();
        for (const member of chamber.members) {
          const key = member.party ?? "";
          counts.set(key, { name: member.party_name, seats: (counts.get(key)?.seats ?? 0) + 1 });
        }
        const parties = [...counts].sort(([x, a], [y, b]) =>
          (PARTY_ORDER.includes(x) ? 0 : 1) - (PARTY_ORDER.includes(y) ? 0 : 1) || b.seats - a.seats);
        return (
          <section key={chamber.key} id={chamber.key} className="part">
            <h2 className="sub">{chamber.name}</h2>
            <p className="seats">
              {parties.map(([party, count]) => (
                <span key={party}><span className={`party p-${party.toLowerCase()}`}>{count.name}</span> <b>{count.seats}</b></span>
              ))}
            </p>
            <div className="seatbar" aria-hidden="true">
              {parties.map(([party, count]) => <span key={party} className={`p-${party.toLowerCase()}`} style={{ flexGrow: count.seats }} />)}
            </div>
            <Elections races={chamber.races ?? []} />
            <ul className="members">
              {chamber.members.map((member) => <MemberCard key={member.id} member={member} races={chamber.races ?? []} />)}
            </ul>
          </section>
        );
      })}
      <p className="soft small" style={{ marginTop: "1.5rem" }}>
        Members and votes come from Open States, which reads the legislature’s own journals. “With party” counts votes where the member sided with most of their own party.
      </p>
    </main>
  );
}

// Every district's election in one list, so a seat can be found without knowing who holds it.
function Elections({ races }: { races: SeatRace[] }) {
  if (!races.length) return null;
  const cycle = Math.max(...races.map((item) => item.cycle));
  const listed = races.filter((item) => item.cycle === cycle);
  return (
    <details className="districts">
      <summary>{cycle} elections · {listed.length} {listed.length === 1 ? "race" : "races"}</summary>
      <ul>
        {listed.map((item) => {
          const position = item.id.match(/-p(\d)(?:-special)?$/)?.[1];
          const winners = item.winners ?? (item.winner ? [item.winner] : []);
          return (
            <li key={item.id}>
              <Link href={`/race/${item.id}`} prefetch={false}>
                <span className="racename">District {item.district}{position && `, Position ${position}`}{item.special && " (special)"}</span>
                {winners.length
                  ? <span className="small">Won by {winners.map((person, index) => (
                      <span key={person.name}>{index > 0 && ", "}<span className={`party p-${(person.party ?? "").toLowerCase()}`}>{person.name}</span></span>
                    ))}</span>
                  : <span className="soft small">{item.candidates} {item.candidates === 1 ? "candidate" : "candidates"}</span>}
              </Link>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

const raceYear = (id: string, races: SeatRace[]) => races.find((item) => item.id === id)?.cycle ?? "";

function MemberCard({ member, races }: { member: Member; races: SeatRace[] }) {
  return (
    <li>
      <Link href={`/candidate/${member.id}`}>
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
      {member.race && <Link className="seatrace" href={`/race/${member.race}`}>{raceYear(member.race, races)} election for this seat</Link>}
    </li>
  );
}
