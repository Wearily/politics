import Link from "next/link";
import { STATE_NAMES, TILES, longDate, races } from "../../lib/data";
import { RaceTiles } from "../../components/RaceTiles";

export const metadata = { title: "2026 Senate races · Politics" };

export default function Races() {
  const all = races();
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  return (
    <main className="page">
      <Link className="wordmark" href="/">Politics</Link>
      <h1 className="h" style={{ marginTop: "1.5rem" }}>2026 Senate races</h1>
      <p className="summary">{all.length} races. Tap a state.</p>

      <RaceTiles tiles={Object.entries(TILES).map(([state, [column, row]]) => {
        const here = byState.get(state);
        return { state, column, row, name: STATE_NAMES[state], raceId: here ? here[0].id : null,
                 label: here ? `${STATE_NAMES[state]}: ${here[0].name}` : STATE_NAMES[state] };
      })} />

      <ul className="racelist">
        {all.map((item) => (
          <li key={item.id}>
            <Link href={`/race/${item.id}`}>
              <span className="racename">{STATE_NAMES[item.state]}{item.special && " (special)"}</span>
              {item.winner
                ? <span className="small">Won by <span className={`party p-${(item.winner.party ?? "").toLowerCase()}`}>{item.winner.name}</span></span>
                : <span className="soft small">{item.candidates} candidates · {longDate(item.general)}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
