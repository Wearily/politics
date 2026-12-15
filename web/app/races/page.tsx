import Link from "next/link";
import { STATE_NAMES, TILES, longDate, races } from "../../lib/data";

export const metadata = { title: "2026 Senate races · Poltics" };

export default function Races() {
  const all = races();
  const byState = new Map<string, typeof all>();
  for (const item of all) byState.set(item.state, [...(byState.get(item.state) ?? []), item]);
  return (
    <main className="page">
      <Link className="wordmark" href="/">Poltics</Link>
      <h1 className="h" style={{ marginTop: "1.5rem" }}>2026 Senate races</h1>
      <p className="summary">{all.length} races. Tap a state.</p>

      <div className="tiles" role="group" aria-label="Map of states with a Senate race">
        {Object.entries(TILES).map(([state, [column, row]]) => {
          const here = byState.get(state);
          const style = { gridColumn: column + 1, gridRow: row + 1 };
          return here
            ? <Link key={state} href={`/race/${here[0].id}`} className="tile on" style={style} aria-label={`${STATE_NAMES[state]}: ${here[0].name}`}>{state}</Link>
            : <span key={state} className="tile" style={style} aria-hidden="true">{state}</span>;
        })}
      </div>
      <div className="key">
        <span><b className="swatch on" /> Senate race in 2026</span>
        <span><b className="swatch" /> No race</span>
      </div>

      <ul className="racelist">
        {all.map((item) => (
          <li key={item.id}>
            <Link href={`/race/${item.id}`}>
              <span className="racename">{STATE_NAMES[item.state]}{item.special && " (special)"}</span>
              <span className="soft small">{item.candidates} candidates · {longDate(item.general)}</span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="soft small">Results are not loaded yet.</p>
    </main>
  );
}
