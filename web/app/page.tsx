import Link from "../components/Go";
import { STATE_NAMES, mapFile, governorRaces, houseRaces, legislatures, presidentRace, senateRaces } from "../lib/data";
import { Search } from "../components/Search";
import { HomeActions } from "../components/HomeActions";
import { ShapeMap } from "../components/ShapeMap";
import { TopBar } from "../components/TopBar";

export default function Landing() {
  const all = senateRaces();
  const house = houseRaces();
  const president = presidentRace();
  const governors = governorRaces();
  const first = new Map<string, (typeof all)[number]>();
  for (const item of all) if (!first.has(item.state)) first.set(item.state, item);
  return (
    <main className="page landing">
      <TopBar />
      <div className="hero">
        <h1>See where you stand, issue by issue.</h1>
        <HomeActions />
      </div>
      <section className="homeraces">
        <h2 className="sub">Then see who is closest to you</h2>
        <Search races={house.map((item) => item.id)} senate={all.map((item) => item.id)} president={president?.id} governor={governors.map((item) => item.id)} statehouses={legislatures().map((item) => item.state.toLowerCase())} />
        <p className="soft small">{all.length} Senate races in 2026. Tap a state.</p>
        <ShapeMap nation name="Map of the states" shapes={mapFile("states")} describe={(feature) => {
          const state = feature.properties?.state as string;
          const here = first.get(state);
          if (!STATE_NAMES[state]) return null;
          return { href: here ? `/race/${here.id}` : null, short: state,
                   label: here ? `${STATE_NAMES[state]}: ${here.name}` : `${STATE_NAMES[state]}: no Senate race this year` };
        }} />
        <Link className="secondary" href="/races">Senate races as a list</Link>
        {house.length > 0 && <Link className="secondary" href="/house">{house.length} House races, with maps</Link>}
        {governors.length > 0 && <Link className="secondary" href="/governors">{governors.length} governor races</Link>}
        {legislatures().length > 0 && <Link className="secondary" href="/legislatures">State legislatures: members and votes</Link>}
        {senateRaces(2028).length > 0 && <Link className="secondary" href="/races/2028">2028 races: who holds each seat</Link>}
        {president && <Link className="secondary" href={`/race/${president.id}`}>President {president.id.split("-")[1]}: who is running</Link>}
      </section>
    </main>
  );
}
