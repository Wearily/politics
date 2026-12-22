import Link from "../../components/Go";
import { STATE_NAMES, longDate, mapFile, governorRaces } from "../../lib/data";
import { Chambers } from "../../components/Chambers";
import { RaceList } from "../../components/RaceList";
import { ShapeMap } from "../../components/ShapeMap";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "2026 governor races · Politics" };

export default function Governors() {
  const all = governorRaces();
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  return (
    <main className="page wide">
      <TopBar />
      <Chambers current="governor" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>2026 governor races</h1>
      <p className="summary">{all.length} races. Tap a state.</p>

      <div className="mapsplit">
      <ShapeMap nation name="Map of the states" shapes={mapFile("states")} describe={(feature) => {
        const state = feature.properties?.state as string;
        const here = byState.get(state);
        if (!STATE_NAMES[state]) return null;
        return { href: here ? `/race/${here[0].id}` : null, short: state,
                 label: here ? `${STATE_NAMES[state]}${here[0].winner ? `: won by ${here[0].winner.name}` : `: ${here[0].candidates} candidates`}${here.length > 1 ? `, and ${here.length - 1} more race` : ""}`
                             : `${STATE_NAMES[state]}: no race this year` };
      }} />

      <RaceList rows={all.map((item) => ({
        id: item.id, state: STATE_NAMES[item.state], special: item.special, winner: item.winner ?? null,
        line: `${item.candidates} candidates · ${longDate(item.general)}`,
      }))} />
      </div>
    </main>
  );
}
