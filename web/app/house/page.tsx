import Link from "next/link";
import { STATE_NAMES, districtName, houseRaces, mapFile } from "../../lib/data";
import { Chambers } from "../../components/Chambers";
import { Search } from "../../components/Search";
import { ShapeMap } from "../../components/ShapeMap";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "2026 House races · Politics" };

export default function House() {
  const all = houseRaces();
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  const states = [...byState.keys()].sort((x, y) => STATE_NAMES[x].localeCompare(STATE_NAMES[y]));
  // A state that is one district goes straight to its race.
  const href = (state: string) => (byState.get(state)!.length === 1 ? `/race/${byState.get(state)![0].id}` : `/house/${state.toLowerCase()}`);
  const count = (state: string) => `${byState.get(state)!.length} ${byState.get(state)!.length === 1 ? "district" : "districts"}`;
  return (
    <main className="page">
      <TopBar />
      <Chambers current="house" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>2026 House races</h1>
      <Search races={all.map((item) => item.id)} senate={[]} />
      <p className="summary">{all.length} districts. Tap a state, or zoom in.</p>

      <ShapeMap nation name="Map of the states" shapes={mapFile("states")}
        districts={Object.fromEntries(all.map((item) => [item.id, `${STATE_NAMES[item.state]} ${districtName(item.district ?? "00")}${item.winner ? `: won by ${item.winner.name}` : ""}`]))}
        describe={(feature) => {
        const state = feature.properties?.state as string;
        return byState.has(state) ? { href: href(state), label: `${STATE_NAMES[state]}: ${count(state)}`, short: state } : null;
      }} />

      <ul className="racelist">
        {states.map((state) => (
          <li key={state}>
            <Link href={href(state)}>
              <span className="racename">{STATE_NAMES[state]}</span>
              <span className="soft small">{count(state)}</span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="soft small">District lines: U.S. Census Bureau, districts of the 120th Congress.</p>
    </main>
  );
}
