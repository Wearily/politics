import { preload } from "react-dom";
import { governorRaces, houseRaces, legislatures, presidentRace, senateRaces } from "../../lib/data";
import { PeopleFinder } from "../../components/PeopleFinder";
import { at } from "../../lib/base";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "Search · Politics" };

export default function SearchPage() {
  preload(at("/data/search.json"), { as: "fetch", crossOrigin: "anonymous" });
  return (
    <main className="page wide">
      <TopBar />
      <h1 className="h">Search</h1>
      <PeopleFinder races={houseRaces().map((item) => item.id)} senate={senateRaces().map((item) => item.id)} president={presidentRace()?.id}
        governor={governorRaces().map((item) => item.id)} statehouses={legislatures().map((item) => item.state.toLowerCase())} />
    </main>
  );
}
