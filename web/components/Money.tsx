import { longDate } from "../lib/data";
import type { MoneyDetail } from "../lib/data";
import { money, moneyShort } from "../lib/format";

// Where the campaign's money came from. This reports who gave and what kind
// of group they are; it leaves what they wanted for the reader to judge.
const SOURCES: { key: keyof NonNullable<MoneyDetail["summary"]>["sources"]; label: string; note: string }[] = [
  { key: "small", label: "Small donors", note: "people who gave $200 or less in total" },
  { key: "large", label: "Larger donors", note: "people who gave more than $200" },
  { key: "earlier", label: "Individuals, earlier years", note: "the FEC’s summary of those years does not split small from larger" },
  { key: "committees", label: "PACs", note: "run by companies, unions, interest groups, other politicians" },
  { key: "party", label: "Party", note: "party committees" },
  { key: "self", label: "The candidate", note: "their own money, given or lent" },
  { key: "transfers", label: "Joint fundraising", note: "from committees that raise money jointly with the campaign" },
  { key: "other", label: "Other", note: "loans, refunds and interest" },
];
const share = (part: number, whole: number) => (whole > 0 ? `${Math.round((part / whole) * 100)}%` : "–");

// The FEC reports in two-year periods; the one a report date falls in, as "2025–26".
// A campaign that began raising in an earlier period says since when.
function period(asOf: string | null | undefined, since?: number | null): string {
  if (!asOf) return since ? ` since ${since}` : "";
  const year = Number(asOf.slice(0, 4)), end = year + (year % 2);
  return since && since < end - 1 ? ` since ${since}` : ` in ${end - 1}–${String(end).slice(2)}`;
}

// `campaign` names the race the money was raised for ("Texas Senate 2026"):
// each race has its own figures, and none of it is a career total.
export function Money({ data, campaign, stateOffice = false }: { data: MoneyDetail | null; campaign?: string; stateOffice?: boolean }) {
  if (!data) {
    return (
      <>
        <h2 className="sub">Money</h2>
        <p className="soft" style={{ marginTop: "0.75rem" }}>
          {stateOffice ? "Money for a state office is filed with the state, not the Federal Election Commission, and is not shown yet."
            : "No fundraising report found for this candidate."}
        </p>
      </>
    );
  }
  const { summary, outside } = data;
  const rows = summary ? SOURCES.filter((source) => summary.sources[source.key] > 0) : [];
  const pacTotal = data.pac_groups.reduce((sum, group) => sum + group.amount, 0);
  const anyOutside = outside.for + outside.against + outside.party_with_campaign > 0;
  return (
    <section className="money">
      <h2 className="sub">Money</h2>
      {summary && (
        <>
          <p className="soft small" style={{ marginTop: "0.6rem" }}>
            {money(summary.total)} raised{campaign && ` for the ${campaign} campaign`}{period(summary.as_of, summary.since)}{summary.as_of && `, reported through ${longDate(summary.as_of)}`}.
          </p>
          <div className="split" role="img" aria-label={rows.map((row) => `${row.label} ${share(summary.sources[row.key], summary.total)}`).join(", ")}>
            {rows.map((row) => <i key={row.key} className={`m-${row.key}`} style={{ flexGrow: summary.sources[row.key] }} />)}
          </div>
          <ul className="sources">
            {rows.map((row) => (
              <li key={row.key}>
                <i className={`m-${row.key}`} />
                <span><b>{row.label}</b><span className="soft small"> {row.note}</span></span>
                <span className="num">{share(summary.sources[row.key], summary.total)}</span>
                <span className="soft small num">{money(summary.sources[row.key])}</span>
              </li>
            ))}
          </ul>
          {summary.large_in_state_share !== null && (
            <p className="small" style={{ marginTop: "0.6rem" }}>
              <b>{Math.round(summary.large_in_state_share * 100)}%</b> of larger donations with an address on file came from inside the state.
            </p>
          )}
        </>
      )}

      {data.pac_groups.length > 0 && (
        <>
          <h3 className="listhead">PAC money by kind of group</h3>
          <ul className="tally">
            {data.pac_groups.map((group) => (
              <li key={group.category}>
                <span className="tallyname">{group.label}</span>
                <span className="tallynum">{money(group.amount)}</span>
                <span className="tallyvotes soft small">{group.count} {group.count === 1 ? "committee" : "committees"} · {share(group.amount, pacTotal)} of PAC money</span>
                <span className="bar2"><i style={{ width: `${(group.amount / data.pac_groups[0].amount) * 100}%` }} /></span>
              </li>
            ))}
          </ul>
          <details className="more">
            <summary>Biggest PAC givers</summary>
            <ul className="plain">
              {data.pac_givers.map((giver) => (
                <li key={giver.name}>
                  <span><b>{giver.name}</b><span className="soft small"> {giver.org ? `${giver.org} · ` : ""}{giver.label}</span></span>
                  <span className="num">{money(giver.amount)}</span>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}

      {data.employers.length > 0 && (
        <details className="more">
          <summary>Where larger donors work</summary>
          <p className="soft small">Employers named by at least three donors. The money is from the people, not the employer.</p>
          <ul className="plain">
            {data.employers.map((employer) => (
              <li key={employer.name}>
                <span><b>{employer.name}</b><span className="soft small"> {employer.donors.toLocaleString("en-US")} donors</span></span>
                <span className="num">{money(employer.amount)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}

      <h3 className="listhead">Outside groups</h3>
      {!anyOutside && <p className="soft small">No outside spending reported for or against this candidate.</p>}
      {anyOutside && (
        <>
          <div className="stats">
            <div><b>{moneyShort(outside.for)}</b><span>spent to help</span></div>
            <div><b>{moneyShort(outside.against)}</b><span>spent against</span></div>
            <div><b>{moneyShort(outside.party_with_campaign)}</b><span>by their party, with the campaign</span></div>
          </div>
          <ul className="plain">{outside.spenders.slice(0, 5).map(spenderRow)}</ul>
          {outside.spenders.length > 5 && (
            <details className="more">
              <summary>Show {outside.spenders.length - 5} more groups</summary>
              <ul className="plain">{outside.spenders.slice(5).map(spenderRow)}</ul>
            </details>
          )}
        </>
      )}
      <p className="soft small" style={{ marginTop: "1.25rem" }}>
        From reports filed with the Federal Election Commission. Outside groups may spend without limit but may not plan it with the campaign.
        A PAC’s kind is the one it registered under; this page does not say what any giver wanted.
      </p>
    </section>
  );
}

type Spender = MoneyDetail["outside"]["spenders"][number];
const spenderRow = (spender: Spender) => (
              <li key={spender.name + spender.supports + spender.coordinated}>
                <span>
                  <b>{spender.name}</b>
                  <span className="soft small"> {spender.label}</span>
                </span>
                <span className="num">
                  <span className={`tag ${spender.coordinated ? "with" : spender.supports ? "for" : "against"}`}>{spender.coordinated ? "With campaign" : spender.supports ? "For" : "Against"}</span> {money(spender.amount)}
                </span>
              </li>
            );
