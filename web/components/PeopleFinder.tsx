"use client";

import Link from "./Go";
import { useEffect, useMemo, useState } from "react";
import { raceTitle } from "../lib/find";
import { NO_FILTERS, OFFICES, PARTIES, STANDINGS, fromAddress, partyLabel, searchPeople, standingLabel, toAddress } from "../lib/people";
import type { Filters, Row } from "../lib/people";
import { STATE_NAMES } from "../lib/places";
import { loadPeople } from "../lib/searchdata";
import { Search } from "./Search";
import type { SearchKnown } from "./Search";
import { Lines } from "./Wait";

// The search page: places and races from the box, and everyone on the site
// below it, narrowed by any mix of state, office, party and standing.

const PAGE = 40;
const STATES = Object.entries(STATE_NAMES).sort(([, x], [, y]) => x.localeCompare(y));

export function PeopleFinder(props: SearchKnown) {
  const [filters, setFilters] = useState<Filters | null>(null);      // null until the address has been read
  const [people, setPeople] = useState<Row[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [shown, setShown] = useState(PAGE);

  useEffect(() => {
    setFilters(fromAddress(window.location.search));
    loadPeople().then(setPeople).catch(() => setFailed(true));
  }, []);
  useEffect(() => {
    if (filters) window.history.replaceState(window.history.state, "", `${window.location.pathname}${toAddress(filters)}`);
  }, [filters]);

  const change = (part: Partial<Filters>) => { setFilters((old) => ({ ...(old ?? NO_FILTERS), ...part })); setShown(PAGE); };
  const result = useMemo(() => (people && filters ? searchPeople(people, filters) : null), [people, filters]);
  if (!filters) return null;

  const narrowed = filters.state || filters.office || filters.party || filters.standing;
  const idle = !narrowed && filters.q.trim().length < 2;
  const pick = (key: keyof Filters, label: string, any: string, options: [string, string][]) => (
    <label>
      <span className="soft small">{label}</span>
      <select aria-label={label} value={filters[key]} onChange={(event) => change({ [key]: event.target.value })}>
        <option value="">{any}</option>
        {options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select>
    </label>
  );

  return (
    <>
      <Search {...props} full initial={filters.q} onText={(q) => change({ q })} />
      <section className="finder" aria-label="People">
        <h2 className="sub">People</h2>
        <div className="picks">
          {pick("state", "State", "All states", STATES)}
          {pick("office", "Office", "Any office", Object.entries(OFFICES))}
          {pick("party", "Party", "Any party", Object.entries(PARTIES))}
          {pick("standing", "Status", "Anyone", Object.entries(STANDINGS))}
          {narrowed && <button type="button" className="textlink" onClick={() => change({ ...NO_FILTERS, q: filters.q })}>Clear filters</button>}
        </div>
        <p className="soft small" role="status">
          {failed ? "The list of people did not load. Check your connection and reload the page."
            : !result ? ""
            : idle ? `${people!.length.toLocaleString("en-US")} people. Type a name or pick a filter.`
            : result.close ? "No exact match. Close spellings:"
            : `${result.rows.length.toLocaleString("en-US")} ${result.rows.length === 1 ? "person" : "people"}`}
        </p>
        {!result && !failed && <Lines rows={8} />}
        {result && !idle && (
          <ul className="hits people">
            {result.rows.slice(0, shown).map(([id, name, race, party, standing]) => (
              <li key={id}>
                <Link href={`/candidate/${id}`}>
                  <span><span className="racename">{name}</span> <span className={`small party p-${(party ?? "").toLowerCase()}`}>{partyLabel(party)}</span></span>
                  <span className="soft small">{[raceTitle(race), standingLabel(standing)].filter(Boolean).join(" · ")}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {result && !idle && result.rows.length > shown && (
          <button type="button" className="secondary" onClick={() => setShown(shown + PAGE)}>Show more</button>
        )}
      </section>
    </>
  );
}
