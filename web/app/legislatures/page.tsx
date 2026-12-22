import Link from "../../components/Go";
import { STATE_NAMES, legislatures, mapFile } from "../../lib/data";
import { ShapeMap } from "../../components/ShapeMap";
import { Chambers } from "../../components/Chambers";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "State legislatures · Politics" };

export default function Legislatures() {
  const all = legislatures();
  return (
    <main className="page wide">
      <TopBar />
      <Chambers current="legislatures" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>State legislatures</h1>
      <p className="summary">{all.length} states. Who sits in each chamber, how they vote and the bills they introduce.</p>
      <div className="mapsplit">
      <ShapeMap nation name="Map of the states" shapes={mapFile("states")} describe={(feature) => {
        const state = feature.properties?.state as string;
        const here = all.find((item) => item.state === state);
        if (!STATE_NAMES[state]) return null;
        return { href: here ? `/legislature/${state.toLowerCase()}` : null, short: state,
                 label: here ? `${here.name}: ${here.members} members` : STATE_NAMES[state] };
      }} />
      <ul className="statelist">
        {[...all].sort((x, y) => STATE_NAMES[x.state].localeCompare(STATE_NAMES[y.state])).map((item) => (
          <li key={item.state}>
            <Link href={`/legislature/${item.state.toLowerCase()}`}>
              <b>{STATE_NAMES[item.state]}</b>
              <span className="soft small">{item.members} members{item.roll_calls > 0 ? ` · ${item.roll_calls.toLocaleString("en-US")} recorded votes` : " · votes not loaded yet"}</span>
            </Link>
          </li>
        ))}
      </ul>
      </div>
    </main>
  );
}
