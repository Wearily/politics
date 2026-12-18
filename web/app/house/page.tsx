import Link from "next/link";
import { STATE_NAMES, TILES, houseRaces } from "../../lib/data";
import { Chambers } from "../../components/Chambers";
import { RaceTiles } from "../../components/RaceTiles";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "2026 House races · Politics" };

export default function House() {
  const all = houseRaces();
  const seats = new Map<string, number>();
  for (const item of all) seats.set(item.state, (seats.get(item.state) ?? 0) + 1);
  const states = [...seats.keys()].sort((x, y) => STATE_NAMES[x].localeCompare(STATE_NAMES[y]));
  return (
    <main className="page">
      <TopBar />
      <Chambers current="house" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>2026 House races</h1>
      <p className="summary">{all.length} districts. Tap a state.</p>

      <RaceTiles what="House race" tiles={Object.entries(TILES).map(([state, [column, row]]) => ({
        state, column, row, name: STATE_NAMES[state], raceId: null,
        href: seats.has(state) ? `/house/${state.toLowerCase()}` : undefined,
        label: `${STATE_NAMES[state]}: ${seats.get(state) ?? 0} districts`,
      }))} />

      <ul className="racelist">
        {states.map((state) => (
          <li key={state}>
            <Link href={`/house/${state.toLowerCase()}`}>
              <span className="racename">{STATE_NAMES[state]}</span>
              <span className="soft small">{seats.get(state)} {seats.get(state) === 1 ? "district" : "districts"}</span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
