import Link from "next/link";
import { STATE_NAMES, TILES, longDate, senateRaces } from "../../lib/data";
import { Chambers } from "../../components/Chambers";
import { RaceList } from "../../components/RaceList";
import { RaceTiles } from "../../components/RaceTiles";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "2026 Senate races · Politics" };

export default function Races() {
  const all = senateRaces();
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  return (
    <main className="page">
      <TopBar />
      <Chambers current="senate" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>2026 Senate races</h1>
      <p className="summary">{all.length} races. Tap a state.</p>

      <RaceTiles tiles={Object.entries(TILES).map(([state, [column, row]]) => {
        const here = byState.get(state);
        return { state, column, row, name: STATE_NAMES[state], raceId: here ? here[0].id : null,
                 label: here ? `${STATE_NAMES[state]}: ${here[0].name}` : STATE_NAMES[state] };
      })} />

      <RaceList rows={all.map((item) => ({
        id: item.id, state: STATE_NAMES[item.state], special: item.special, winner: item.winner ?? null,
        line: `${item.candidates} candidates · ${longDate(item.general)}`,
      }))} />
    </main>
  );
}
