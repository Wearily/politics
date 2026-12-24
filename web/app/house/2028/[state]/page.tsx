import { HouseStateRaces, houseStates } from "../../../../components/HouseRaces";
import { STATE_NAMES } from "../../../../lib/data";

type Params = { params: Promise<{ state: string }> };

export function generateStaticParams() {
  return houseStates(2028).map((state) => ({ state: state.toLowerCase() }));
}

export async function generateMetadata({ params }: Params) {
  return { title: `${STATE_NAMES[(await params).state.toUpperCase()]} House races, 2028 · Politics` };
}

export default async function HouseState2028({ params }: Params) {
  return <HouseStateRaces state={(await params).state.toUpperCase()} cycle={2028} />;
}
