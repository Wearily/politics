import Link from "./Go";
import { CYCLES, cycleOf, races } from "../lib/data";

// The election years on file for one office, and the way between them.
export function YearTabs({ office, cycle, path, state }: { office: "senate" | "house" | "governor"; cycle: number; path: string; state?: string }) {
  const years = CYCLES.filter((year) => races().some((item) => (item.office ?? "senate") === office && cycleOf(item) === year && (!state || item.state === state)));
  if (years.length < 2) return null;
  return (
    <nav className="years" aria-label="Election year">
      {years.map((year) => (
        <Link key={year} href={`${path}${year === CYCLES[0] ? "" : `/${year}`}${state ? `/${state.toLowerCase()}` : ""}`} aria-current={year === cycle ? "page" : undefined}>{year}</Link>
      ))}
    </nav>
  );
}
