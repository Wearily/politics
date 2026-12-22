import Link from "../../../components/Go";
import { STATE_NAMES, districtName, houseRaces, longDate, mapFile } from "../../../lib/data";
import { RaceList } from "../../../components/RaceList";
import { Search } from "../../../components/Search";
import { ShapeMap } from "../../../components/ShapeMap";
import { TopBar } from "../../../components/TopBar";

const states = () => [...new Set(houseRaces().map((item) => item.state))];

export function generateStaticParams() {
  return states().map((state) => ({ state: state.toLowerCase() }));
}

export async function generateMetadata({ params }: { params: Promise<{ state: string }> }) {
  return { title: `${STATE_NAMES[(await params).state.toUpperCase()]} House races · Politics` };
}

export default async function HouseState({ params }: { params: Promise<{ state: string }> }) {
  const state = (await params).state.toUpperCase();
  const here = houseRaces().filter((item) => item.state === state);
  const known = new Map(here.map((item) => [item.id, item]));
  return (
    <main className="page wide">
      <TopBar />
      <p className="crumb"><Link href="/house">All House races</Link></p>
      <h1 className="h">{STATE_NAMES[state]} House races</h1>
      <p className="summary">{here.length} {here.length === 1 ? "district" : "districts"} · {longDate(here[0]?.general ?? null)}</p>
      <Search races={here.map((item) => item.id)} senate={[]} within={state} />
      <div className={here.length > 1 ? "mapsplit" : undefined}>
      {here.length > 1 && (
        <ShapeMap name={`Map of ${STATE_NAMES[state]}'s districts`} shapes={mapFile(`cd/${state.toLowerCase()}`)} describe={(feature) => {
          const race = known.get(feature.properties?.race as string);
          if (!race) return null;
          const district = feature.properties?.district as string;
          return { href: `/race/${race.id}`, short: String(Number(district)),
                   label: `${districtName(district)}${race.winner ? `: won by ${race.winner.name}` : ""}` };
        }} />
      )}
      <RaceList rows={here.map((item) => ({
        id: item.id, state: districtName(item.district ?? "00"), special: item.special, winner: item.winner ?? null,
        line: `${item.candidates} ${item.candidates === 1 ? "candidate" : "candidates"}`,
      }))} />
      </div>
      <p className="soft small">District lines: U.S. Census Bureau, districts of the 120th Congress.</p>
    </main>
  );
}
