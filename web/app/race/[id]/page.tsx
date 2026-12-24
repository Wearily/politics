import Link from "../../../components/Go";
import { CYCLES, STATE_CHAMBERS, STATE_NAMES, cycleOf, legislature, longDate, race, races, seatName, stateRaces, resultLines } from "../../../lib/data";
import type { Race } from "../../../lib/data";
import { Chambers } from "../../../components/Chambers";
import { RaceField } from "../../../components/RaceField";
import { at } from "../../../lib/base";
import { seatAnchor } from "../../../lib/seats";
import { TopBar } from "../../../components/TopBar";

export function generateStaticParams() {
  return [...races(), ...stateRaces()].map((item) => ({ id: item.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }) {
  const data = race((await params).id);
  return { title: `${seatName(data)} ${data.cycle ?? 2026} · Politics` };
}

// "Michigan Legislature", for the way back from a district's race.
function legislatureName(state: string): string {
  try { return legislature(state).name; } catch { return `${STATE_NAMES[state]} legislature`; }
}

// The district on its chamber's map.
function onMap(data: Race): string | null {
  try {
    for (const chamber of legislature(data.state).chambers) {
      const seat = chamber.races?.find((item) => item.id === data.id);
      if (seat) return `/legislature/${data.state.toLowerCase()}/#${seatAnchor(data.state, chamber.key, seat.district)}`;
    }
  } catch { /* no legislature on file for this state */ }
  return null;
}

// One line on how the winner is decided, from the race's rules.
function method(data: Race): string {
  const { primary_type, primary_method, general_method } = data.rules;
  const seats = data.seats ?? 1;
  if (seats > 1) return `This district elects ${seats} members at once. Each party can nominate up to ${seats}, each voter can pick up to ${seats}, and the ${seats} with the most votes win.`;
  if (general_method === "electoral_college") return "Each party picks a nominee through state primaries and caucuses; the Electoral College decides the general election.";
  if (primary_type === "top_four") return "All candidates run in one primary; the top four advance to a ranked-choice general.";
  if (primary_type === "top_two") return "All candidates run in one primary; the top two advance to the general.";
  if (general_method === "ranked_choice") return "Voters rank candidates; the lowest is dropped until one has a majority.";
  if (general_method === "majority_runoff") return "A candidate needs a majority; if nobody gets one, the top two go to a runoff.";
  if (primary_method === "majority_runoff") return "Party primaries go to a runoff if nobody clears the threshold; most votes wins the general.";
  return "Party primaries, then a general won by whoever gets the most votes.";
}

export default async function RacePage({ params }: { params: Promise<{ id: string }> }) {
  const data = race((await params).id);
  const national = data.office === "president";
  const later = !national && cycleOf(data) !== CYCLES[0] ? `/${data.cycle}` : "";
  const stateSeat = Boolean(data.office && STATE_CHAMBERS[data.office]);
  const map = stateSeat ? onMap(data) : null;
  return (
    <main className="page wide">
      <TopBar />
      {national && <Chambers current="president" />}
      <p className="crumb">
        {national ? null : stateSeat ? <Link href={`/legislature/${data.state.toLowerCase()}`}>{legislatureName(data.state)}</Link> : data.office === "governor" ? <Link href={`/governors${later}`}>All governor races</Link> : data.office === "house"
          ? (data.nonvoting ? <Link href={`/house${later}`}>All House races</Link> : <Link href={`/house${later}/${data.state.toLowerCase()}`}>{STATE_NAMES[data.state]} House races</Link>)
          : <Link href={`/races${later}`}>All Senate races</Link>}
        {map && <> · <a href={at(map)}>District map</a></>}
      </p>
      <h1 className="h">{seatName(data)}{(national || later) && ` ${data.cycle}`}{data.special && " (special election)"}</h1>
      {data.nonvoting && <p className="soft small">A non-voting seat: the delegate sits on committees and speaks in the House, but has no vote when the full House passes a bill.</p>}
      <dl className="facts">
        <div><dt>General election</dt><dd>{longDate(data.dates.general)}</dd></div>
        {data.dates.primary && <div><dt>Primary</dt><dd>{longDate(data.dates.primary)}</dd></div>}
        {data.dates.primary_runoff && <div><dt>Primary runoff, if needed</dt><dd>{longDate(data.dates.primary_runoff)}</dd></div>}
        {data.dates.general_runoff && <div><dt>General runoff, if needed</dt><dd>{longDate(data.dates.general_runoff)}</dd></div>}
      </dl>
      {data.holder && (data.holder.plans === "retiring" || data.holder.plans === "term_limited") && (
        <p className="small"><Link href={`/candidate/${data.holder.id}`}>{data.holder.name}</Link> holds this seat and {data.holder.plans === "retiring" ? "is not running again" : "cannot run again because of term limits"}.</p>
      )}
      <p className="soft small">{method(data)}{!data.rules.verified && (
        data.rules.check === "agrees" ? (data.rules.check_basis === "calendar and count" ? " (Matches the FEC’s election calendar and how the count went.)" : data.rules.check_basis === "count" ? " (Fits how the count went.)" : " (Matches the FEC’s election calendar.)")
        : data.rules.check === "differs" ? (data.rules.check_basis === "count" ? " (Under review: the count does not fit this rule.)" : " (Under review: the FEC’s election calendar does not match this rule.)")
        : " (Rule not yet checked.)")}</p>

      {stateSeat && data.held
        && !data.candidates.some((person) => person.ballots?.some((ballot) => ballot.startsWith("general:"))) && (
        <p className="soft small">Only the primaries are loaded for this seat. Our source does not have the general election count yet.</p>
      )}
      {(data.seats ?? 1) > 1 && <p className="soft small">Percentages are shares of all votes cast, and most people cast more than one, so a winner’s share can look low.</p>}
      <RaceField lines={resultLines(data.id)} raceId={data.id} candidates={data.candidates} byParty={data.rules.primary_type === "partisan"} polls={data.polls} />
      {national ? (
        <p className="soft small" style={{ marginTop: "1.5rem" }}>
          Listed: people who have declared, formed an exploratory committee, or said in public that they are interested in running,
          as kept on Wikipedia’s pages for each party’s primaries, plus everyone registered with the Federal Election Commission for
          this race who has raised or spent at least $5,000. People the press has only guessed about are not listed.
          Someone barred from being elected again is left out.
        </p>
      ) : stateSeat ? (
        <p className="soft small" style={{ marginTop: "1.5rem" }}>
          Listed: everyone who took at least 1% of the vote in a primary or the general election for this seat, as given on
          Wikipedia, which cites the state’s election office. Campaign money for a state office is filed with the state, not the
          Federal Election Commission, and is not shown yet. A candidate who sits in the legislature has their votes there on
          their own page.
        </p>
      ) : later ? (
        <p className="soft small" style={{ marginTop: "1.5rem" }}>
          This race is years off, so the list is short. It has whoever holds the seat, unless they have said they are not running,
          and people who have announced, as kept on <a href={data.holder?.source ?? "https://en.wikipedia.org/wiki/2028_United_States_elections"}>Wikipedia’s page for these
          elections</a>{data.office !== "governor" && ", plus everyone registered with the Federal Election Commission for this race who has raised or spent at least $5,000"}.
          People others have only guessed about are not listed.
        </p>
      ) : data.office === "governor" ? (
        <p className="soft small" style={{ marginTop: "1.5rem" }}>
          Listed: everyone who took at least 1% of the vote in a primary or the general election, as given on Wikipedia, which
          cites the state’s election office. Campaign money for a state office is filed with the state, not the Federal Election
          Commission, and is not shown yet. Positions come from votes in Congress, so most candidates here have none on file.
        </p>
      ) : <p className="soft small" style={{ marginTop: "1.5rem" }}>
        Listed: everyone who registered with the Federal Election Commission for this seat and raised or spent at least $5,000.
        Those who reached a ballot come first, by votes; the rest by money raised. Results are the finished counts as given on
        Wikipedia, which cites each state’s election office.
      </p>}
    </main>
  );
}
