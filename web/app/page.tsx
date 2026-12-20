import Link from "next/link";
import { STATE_NAMES, TILES, houseRaces, presidentRace, senateRaces } from "../lib/data";
import { Search } from "../components/Search";
import { HomeActions } from "../components/HomeActions";
import { RaceTiles } from "../components/RaceTiles";
import { TopBar } from "../components/TopBar";

export default function Landing() {
  const all = senateRaces();
  const house = houseRaces();
  const president = presidentRace();
  const first = new Map<string, (typeof all)[number]>();
  for (const item of all) if (!first.has(item.state)) first.set(item.state, item);
  return (
    <main className="page landing">
      <TopBar />
      <h1>See where you stand, issue by issue.</h1>
      <HomeActions />
      <section className="homeraces">
        <h2 className="sub">Then see who is closest to you</h2>
        <Search races={house.map((item) => item.id)} senate={all.map((item) => item.id)} president={president?.id} />
        <p className="soft small">{all.length} Senate races in 2026. Tap a state.</p>
        <RaceTiles tiles={Object.entries(TILES).map(([state, [column, row]]) => {
          const here = first.get(state);
          return { state, column, row, name: STATE_NAMES[state], raceId: here ? here.id : null,
                   label: here ? `${STATE_NAMES[state]}: ${here.name}` : STATE_NAMES[state] };
        })} />
        <Link className="secondary" href="/races">Senate races as a list</Link>
        {house.length > 0 && <Link className="secondary" href="/house">{house.length} House races, with maps</Link>}
        {president && <Link className="secondary" href={`/race/${president.id}`}>President {president.id.split("-")[1]}: who is running</Link>}
      </section>
    </main>
  );
}
