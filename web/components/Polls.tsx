import type { ContestPolls, Poll } from "../lib/data";

// Polls for one contest: every poll with what a reader needs to judge it, the
// averages published by named trackers, and this site's own plain average.
// Nothing here is a forecast.
const day = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const dayYear = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const span = (poll: Poll) => (poll.start && poll.start !== poll.end ? `${day(poll.start)} – ${dayYear(poll.end)}` : dayYear(poll.end));
const VOTERS: Record<string, string> = { LV: "likely voters", RV: "registered voters", A: "adults", V: "voters" };
const lead = (margin: number, ahead: string, behind: string) =>
  margin === 0 ? "a tie" : `${margin > 0 ? ahead : behind} +${Math.abs(margin).toFixed(1)}`;
const last = (name: string) => name.split(" ").slice(-1)[0];

export function Polls({ data }: { data: ContestPolls | null }) {
  if (!data || (data.polls.length === 0 && data.trackers.length === 0)) {
    return (
      <section className="polls">
        <h2 className="sub">Polls</h2>
        <p className="soft small" style={{ marginTop: "0.75rem" }}>No public polls found for this contest.</p>
      </section>
    );
  }
  const main = data.candidates.slice(0, 2);
  const names = Object.fromEntries(data.candidates.map((person) => [person.id, person.name]));
  const { average, average_independent: independent, miss } = data;
  return (
    <section className="polls">
      <h2 className="sub">Polls</h2>

      {average && (
        <>
          <p className="soft small" style={{ marginTop: "0.6rem" }}>
            Average of {average.polls} {average.polls === 1 ? "poll" : "polls"} that finished {day(average.from)} – {dayYear(average.to)}
          </p>
          <ul className="tally">
            {data.candidates.filter((person) => average.values[person.id] !== undefined)
              .sort((x, y) => average.values[y.id] - average.values[x.id]).map((person) => (
                <li key={person.id}>
                  <span className="tallyname">{person.name}</span>
                  <span className="tallynum">{average.values[person.id].toFixed(1)}%</span>
                  <span className="bar2"><i style={{ width: `${average.values[person.id]}%` }} /></span>
                </li>
              ))}
          </ul>
          {independent && independent.polls !== average.polls && main.length === 2
            && independent.values[main[0].id] !== undefined && independent.values[main[1].id] !== undefined && (
            <p className="soft small">
              Leaving out pollsters tied to a party ({independent.polls} left):{" "}
              {lead(independent.values[main[0].id] - independent.values[main[1].id], last(main[0].name), last(main[1].name))}.
            </p>
          )}
        </>
      )}

      {miss && (
        <div className="notice miss">
          <h3>Polls against the result</h3>
          <p className="small">
            Final average: <b>{lead(miss.polled_margin, last(names[miss.winner]), last(names[miss.runner_up]))}</b>.
            {" "}Result: <b>{lead(miss.actual_margin, last(names[miss.winner]), last(names[miss.runner_up]))}</b>.
          </p>
          <p className="soft small">
            {Math.abs(miss.difference) < 0.05 ? "The polls matched the result."
              : `The polls were off by ${Math.abs(miss.difference).toFixed(1)} points, ${miss.difference > 0 ? "understating" : "overstating"} ${last(names[miss.winner])}.`}
          </p>
        </div>
      )}

      {data.trend.length > 2 && main.length === 2 && <Trend data={data} />}

      {data.trackers.length > 0 && (
        <>
          <h3 className="listhead">What poll trackers said</h3>
          <ul className="plain">
            {data.trackers.map((tracker) => (
              <li key={tracker.pollster}>
                <span>
                  {tracker.url ? <a href={tracker.url}><b>{tracker.pollster}</b></a> : <b>{tracker.pollster}</b>}
                  <span className="soft small"> through {day(tracker.end)}</span>
                </span>
                <span className="num">{numbers(tracker, main)}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {data.polls.length > 0 && (
        <details className="more">
          <summary>All {data.polls.length} polls</summary>
          <ul className="polllist">
            {data.polls.map((poll, index) => (
              <li key={index}>
                <span>
                  {poll.url ? <a href={poll.url}><b>{poll.pollster}</b></a> : <b>{poll.pollster}</b>}
                  {poll.partisan && <span className="tag">{poll.partisan === "R" ? "Republican-tied" : "Democratic-tied"}</span>}
                  {poll.paid_by_a_side && <span className="tag">Paid for by a side</span>}
                </span>
                <span className="num">{numbers(poll, main)}</span>
                <span className="soft small pollmeta">
                  {span(poll)}
                  {poll.sample && ` · ${poll.sample.toLocaleString("en-US")} ${VOTERS[poll.population ?? ""] ?? "people"}`}
                  {poll.moe !== null && ` · ±${poll.moe}`}
                  {poll.undecided !== null && ` · ${poll.undecided}% undecided`}
                  {poll.sponsor && !poll.paid_by_a_side && ` · ${poll.sponsor.replace(/^Poll /, "").replace(/^s/, "S")}`}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}

      <p className="soft small" style={{ marginTop: "1rem" }}>
        The average is each pollster’s most recent poll from the three weeks before the vote, added up and divided, with no weighting.
        Polls paid for by a campaign, a party or a group backing a candidate are listed but not counted.
        Polls are as listed on Wikipedia; each links to the pollster’s own release where one is given.
      </p>
    </section>
  );
}

function numbers(poll: Poll, main: { id: number; name: string }[]) {
  return main.filter((person) => poll.values[person.id] !== undefined)
    .map((person) => `${last(person.name)} ${poll.values[person.id]}`).join(" · ");
}

// The average over time for the two leading candidates, with each poll as a dot.
// The first candidate is the solid line and filled dots, the second dashed and hollow.
function Trend({ data }: { data: ContestPolls }) {
  const [a, b] = data.candidates;
  const W = 320, H = 170, L = 26, R = 62, T = 10, B = 22;
  const time = (iso: string) => Date.parse(`${iso}T12:00:00Z`);
  const start = time(data.trend[0].date), end = time(data.held ?? data.trend[data.trend.length - 1].date);
  const dots = data.polls.filter((poll) => !poll.paid_by_a_side && time(poll.end) >= start
    && poll.values[a.id] !== undefined && poll.values[b.id] !== undefined);
  const all = [...data.trend.flatMap((point) => [point.values[a.id], point.values[b.id]]),
               ...dots.flatMap((poll) => [poll.values[a.id], poll.values[b.id]])].filter((value) => value !== undefined);
  const low = Math.floor((Math.min(...all) - 2) / 5) * 5, high = Math.ceil((Math.max(...all) + 2) / 5) * 5;
  const x = (iso: string) => L + ((time(iso) - start) / Math.max(1, end - start)) * (W - L - R);
  const y = (value: number) => T + (1 - (value - low) / (high - low)) * (H - T - B);
  const path = (id: number) => data.trend.filter((point) => point.values[id] !== undefined)
    .map((point, index) => `${index ? "L" : "M"}${x(point.date).toFixed(1)},${y(point.values[id]).toFixed(1)}`).join(" ");
  const final = data.trend[data.trend.length - 1];
  const ticks = []; for (let value = low; value <= high; value += 5) ticks.push(value);
  // Keep the two end labels from sitting on top of each other.
  let ya = y(final.values[a.id]), yb = y(final.values[b.id]);
  if (Math.abs(ya - yb) < 11) { const mid = (ya + yb) / 2, up = ya <= yb ? -1 : 1; ya = mid + up * 5.5; yb = mid - up * 5.5; }
  return (
    <figure className="trend">
      <svg viewBox={`0 0 ${W} ${H}`} role="img"
           aria-label={`Poll average over time. Latest: ${a.name} ${final.values[a.id]}, ${b.name} ${final.values[b.id]}.`}>
        {ticks.map((value) => (
          <g key={value}>
            <line x1={L} x2={W - R} y1={y(value)} y2={y(value)} className="grid" />
            <text x={L - 4} y={y(value) + 3} textAnchor="end" className="axis">{value}</text>
          </g>
        ))}
        {dots.map((poll, index) => (
          <g key={index}>
            <circle cx={x(poll.end)} cy={y(poll.values[a.id])} r="1.6" className="dot-a" />
            <circle cx={x(poll.end)} cy={y(poll.values[b.id])} r="1.6" className="dot-b" />
          </g>
        ))}
        <path d={path(a.id)} className="line-a" />
        <path d={path(b.id)} className="line-b" />
        <text x={W - R + 5} y={ya + 3} className="endlabel">{last(a.name)} {final.values[a.id]}</text>
        <text x={W - R + 5} y={yb + 3} className="endlabel">{last(b.name)} {final.values[b.id]}</text>
        <text x={L} y={H - 6} className="axis">{dayYear(data.trend[0].date)}</text>
        <text x={W - R} y={H - 6} textAnchor="end" className="axis">{day(data.held ?? final.date)}</text>
      </svg>
      <figcaption className="soft small">
        Lines: this site’s average, drawn where at least three pollsters had polled. Dots: single polls. Solid and filled is {last(a.name)}; dashed and hollow is {last(b.name)}.
      </figcaption>
    </figure>
  );
}
