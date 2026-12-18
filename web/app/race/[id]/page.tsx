import Link from "next/link";
import { STATE_NAMES, longDate, race, races, seatName } from "../../../lib/data";
import type { Race } from "../../../lib/data";
import { RaceField } from "../../../components/RaceField";
import { TopBar } from "../../../components/TopBar";

export function generateStaticParams() {
  return races().map((item) => ({ id: item.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }) {
  return { title: `${seatName(race((await params).id))} 2026 · Politics` };
}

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

export default async function RacePage({ params }: { params: Promise<{ id: string }> }) {
  const data = race((await params).id);
  return (
    <main className="page wide">
      <TopBar />
      <p className="crumb">
        {data.office === "house"
          ? <Link href={`/house/${data.state.toLowerCase()}`}>{STATE_NAMES[data.state]} House races</Link>
          : <Link href="/races">All Senate races</Link>}
      </p>
      <h1 className="h">{seatName(data)}{data.special && " (special election)"}</h1>
      <dl className="facts">
        <div><dt>General election</dt><dd>{longDate(data.dates.general)}</dd></div>
        {data.dates.primary && <div><dt>Primary</dt><dd>{longDate(data.dates.primary)}</dd></div>}
        {data.dates.primary_runoff && <div><dt>Primary runoff, if needed</dt><dd>{longDate(data.dates.primary_runoff)}</dd></div>}
        {data.dates.general_runoff && <div><dt>General runoff, if needed</dt><dd>{longDate(data.dates.general_runoff)}</dd></div>}
      </dl>
      <p className="soft small">{method(data)}{!data.rules.verified && " (Rule not yet checked against the state’s election office.)"}</p>

      <RaceField raceId={data.id} candidates={data.candidates} byParty={data.rules.primary_type === "partisan"} polls={data.polls} />
      <p className="soft small" style={{ marginTop: "1.5rem" }}>
        Listed: everyone who registered with the Federal Election Commission for this seat and raised or spent at least $5,000.
        Those who reached a ballot come first, by votes; the rest by money raised. Results are the finished counts as given on
        Wikipedia, which cites each state’s election office.
      </p>
    </main>
  );
}
