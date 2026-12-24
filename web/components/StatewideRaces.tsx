import { STATE_NAMES, governorRaces, longDate, mapFile, seatLine, senateRaces } from "../lib/data";
import { Chambers } from "./Chambers";
import { RaceList } from "./RaceList";
import { ShapeMap } from "./ShapeMap";
import { TopBar } from "./TopBar";
import { YearTabs } from "./YearTabs";

const OFFICE = {
  senate: { title: "Senate races", path: "/races", list: senateRaces },
  governor: { title: "governor races", path: "/governors", list: governorRaces },
};
export const statewideTitle = (office: keyof typeof OFFICE, cycle: number) => `${cycle} ${OFFICE[office].title} · Politics`;

// Every race of one year for an office with one seat per state: a map, and the same as a list.
export function StatewideRaces({ office, cycle }: { office: keyof typeof OFFICE; cycle: number }) {
  const { title, path, list } = OFFICE[office];
  const all = list(cycle);
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  return (
    <main className="page wide">
      <TopBar />
      <Chambers current={office} />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>{cycle} {title}</h1>
      <YearTabs office={office} cycle={cycle} path={path} />
      <p className="summary">{all.length} races. Tap a state.</p>

      <div className="mapsplit">
      <ShapeMap nation name="Map of the states" shapes={mapFile("states")} describe={(feature) => {
        const state = feature.properties?.state as string;
        const here = byState.get(state);
        if (!STATE_NAMES[state]) return null;
        return { href: here ? `/race/${here[0].id}` : null, short: state,
                 label: here ? `${STATE_NAMES[state]}: ${here[0].winner ? `won by ${here[0].winner.name}` : seatLine(here[0])}${here.length > 1 ? `, and ${here.length - 1} more race` : ""}`
                             : `${STATE_NAMES[state]}: no race in ${cycle}` };
      }} />

      <RaceList rows={all.map((item) => ({
        id: item.id, state: STATE_NAMES[item.state], special: item.special, winner: item.winner ?? null,
        line: item.holder ? seatLine(item) : `${seatLine(item)} · ${longDate(item.general)}`,
      }))} />
      </div>
    </main>
  );
}
