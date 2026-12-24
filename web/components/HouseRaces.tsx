import Link from "./Go";
import { CYCLES, NON_VOTING, STATE_NAMES, districtName, houseRaces, longDate, mapFile, seatLine } from "../lib/data";
import { Chambers } from "./Chambers";
import { RaceList } from "./RaceList";
import { Search } from "./Search";
import { ShapeMap } from "./ShapeMap";
import { TopBar } from "./TopBar";
import { YearTabs } from "./YearTabs";

const base = (cycle: number) => (cycle === CYCLES[0] ? "/house" : `/house/${cycle}`);
const LINES = "District lines: U.S. Census Bureau, districts of the 120th Congress.";
const later = (cycle: number) => (cycle === CYCLES[0] ? "" : ` A state can redraw its districts before ${cycle}.`);
export const houseStates = (cycle: number) => [...new Set(houseRaces(cycle).map((item) => item.state))];

export function HouseRaces({ cycle }: { cycle: number }) {
  const all = houseRaces(cycle);
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  const states = [...byState.keys()].sort((x, y) => STATE_NAMES[x].localeCompare(STATE_NAMES[y]));
  // A state that is one district goes straight to its race.
  const href = (state: string) => (byState.get(state)!.length === 1 ? `/race/${byState.get(state)![0].id}` : `${base(cycle)}/${state.toLowerCase()}`);
  const count = (state: string) => NON_VOTING.has(state) ? "Delegate, no vote on the floor" : `${byState.get(state)!.length} ${byState.get(state)!.length === 1 ? "district" : "districts"}`;
  const voting = all.filter((item) => !NON_VOTING.has(item.state));
  const delegates = ["DC", "PR", "VI", "GU", "AS", "MP"];
  return (
    <main className="page wide">
      <TopBar />
      <Chambers current="house" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>{cycle} House races</h1>
      <YearTabs office="house" cycle={cycle} path="/house" />
      {cycle === CYCLES[0] && <Search races={all.map((item) => item.id)} senate={[]} />}
      <p className="summary">{voting.length} districts{all.length > voting.length && ` and ${all.length - voting.length} non-voting delegates`}. Tap a state, or zoom in.</p>

      <div className="mapsplit">
      <ShapeMap nation name="Map of the states" shapes={mapFile("states")} year={cycle === CYCLES[0] ? undefined : cycle}
        insetsTitle="Non-voting"
        insets={delegates.filter((code) => byState.has(code) || code === "PR").map((code) => ({
          short: code, href: byState.has(code) ? href(code) : null,
          label: byState.has(code) ? `${STATE_NAMES[code]}: delegate, no vote on the floor`
                                   : `${STATE_NAMES[code]}: resident commissioner, next elected in 2028`,
        }))}
        districts={Object.fromEntries(voting.map((item) => [item.id.slice(0, 5), `${STATE_NAMES[item.state]} ${districtName(item.district ?? "00")}${item.winner ? `: won by ${item.winner.name}` : item.holder ? `: held by ${item.holder.name}` : ""}`]))}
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
      <p className="soft small">{LINES}{later(cycle)}</p>
    </main>
  );
}

export function HouseStateRaces({ state, cycle }: { state: string; cycle: number }) {
  const here = houseRaces(cycle).filter((item) => item.state === state);
  const known = new Map(here.map((item) => [item.id.slice(0, 5), item]));
  return (
    <main className="page wide">
      <TopBar />
      <p className="crumb"><Link href={base(cycle)}>All {cycle} House races</Link></p>
      <h1 className="h">{STATE_NAMES[state]} House races, {cycle}</h1>
      <YearTabs office="house" cycle={cycle} path="/house" state={state} />
      <p className="summary">{here.length} {here.length === 1 ? "district" : "districts"} · {longDate(here[0]?.general ?? null)}</p>
      {cycle === CYCLES[0] && <Search races={here.map((item) => item.id)} senate={[]} within={state} />}
      <div className={here.length > 1 ? "mapsplit" : undefined}>
      {here.length > 1 && (
        <ShapeMap name={`Map of ${STATE_NAMES[state]}'s districts`} shapes={mapFile(`cd/${state.toLowerCase()}`)} describe={(feature) => {
          const race = known.get(feature.properties?.race as string);
          if (!race) return null;
          const district = feature.properties?.district as string;
          return { href: `/race/${race.id}`, short: String(Number(district)),
                   label: `${districtName(district)}${race.winner ? `: won by ${race.winner.name}` : race.holder ? `: held by ${race.holder.name}` : ""}` };
        }} />
      )}
      <RaceList rows={here.map((item) => ({
        id: item.id, state: districtName(item.district ?? "00"), special: item.special, winner: item.winner ?? null, line: seatLine(item),
      }))} />
      </div>
      <p className="soft small">{LINES}{later(cycle)}</p>
    </main>
  );
}
