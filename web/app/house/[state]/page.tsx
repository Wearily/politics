import Link from "next/link";
import { STATE_NAMES, districtName, houseRaces, longDate } from "../../../lib/data";
import { RaceList } from "../../../components/RaceList";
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
  return (
    <main className="page">
      <TopBar />
      <p className="crumb"><Link href="/house">All House races</Link></p>
      <h1 className="h">{STATE_NAMES[state]} House races</h1>
      <p className="summary">{here.length} {here.length === 1 ? "district" : "districts"} · {longDate(here[0]?.general ?? null)}</p>
      <RaceList rows={here.map((item) => ({
        id: item.id, state: districtName(item.district ?? "00"), special: item.special, winner: item.winner ?? null,
        line: `${item.candidates} ${item.candidates === 1 ? "candidate" : "candidates"}`,
      }))} />
    </main>
  );
}
