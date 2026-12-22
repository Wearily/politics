import Link from "../../components/Go";
import { NON_VOTING, STATE_NAMES, districtName, houseRaces, mapFile } from "../../lib/data";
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
  const count = (state: string) => NON_VOTING.has(state) ? "Delegate, no vote on the floor" : `${byState.get(state)!.length} ${byState.get(state)!.length === 1 ? "district" : "districts"}`;
  const voting = all.filter((item) => !NON_VOTING.has(item.state));
  const delegates = ["DC", "PR", "VI", "GU", "AS", "MP"];
  return (
    <main className="page wide">
      <TopBar />
      <Chambers current="house" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>2026 House races</h1>
      <Search races={all.map((item) => item.id)} senate={[]} />
      <p className="summary">{voting.length} districts{all.length > voting.length && ` and ${all.length - voting.length} non-voting delegates`}. Tap a state, or zoom in.</p>

      <div className="mapsplit">
      <ShapeMap nation name="Map of the states" shapes={mapFile("states")}
        insetsTitle="Non-voting"
        insets={delegates.filter((code) => byState.has(code) || code === "PR").map((code) => ({
          short: code, href: byState.has(code) ? href(code) : null,
          label: byState.has(code) ? `${STATE_NAMES[code]}: delegate, no vote on the floor`
                                   : `${STATE_NAMES[code]}: resident commissioner, next elected in 2028`,
        }))}
        districts={Object.fromEntries(voting.map((item) => [item.id, `${STATE_NAMES[item.state]} ${districtName(item.district ?? "00")}${item.winner ? `: won by ${item.winner.name}` : ""}`]))}
        describe={(feature) => {
        const state = feature.properties?.state as string;
        return byState.has(state) && !NON_VOTING.has(state) ? { href: href(state), label: `${STATE_NAMES[state]}: ${count(state)}`, short: state } : null;
      }} />

      <ul className="racelist two">
        {states.map((state) => (
          <li key={state}>
            <Link href={href(state)}>
              <span className="racename">{STATE_NAMES[state]}</span>
              <span className="soft small">{count(state)}</span>
            </Link>
          </li>
        ))}
      </ul>
      </div>
      <p className="soft small">District lines: U.S. Census Bureau, districts of the 120th Congress.</p>
    </main>
  );
}
