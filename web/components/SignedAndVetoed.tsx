import type { Desk, DeskBill } from "../lib/data";
import { longDate } from "../lib/format";

const FIRST = 5;

function Bills({ title, bills, total }: { title: string; bills: DeskBill[]; total: number }) {
  if (bills.length === 0) return null;
  const row = (bill: DeskBill) => (
    <li key={bill.bill + bill.date}>
      {bill.url ? <a href={bill.url}>{bill.bill}</a> : <b>{bill.bill}</b>}
      <span>{bill.title}</span>
      <span className="soft small">{longDate(bill.date)}{bill.overridden && " · The legislature overrode this veto"}</span>
    </li>
  );
  return (
    <>
      <h3 className="sub small">{title}</h3>
      <ul className="billlist">{bills.slice(0, FIRST).map(row)}</ul>
      {bills.length > FIRST && (
        <details className="more">
          <summary>Show {bills.length - FIRST} more{total > bills.length && ` of ${total.toLocaleString("en-US")}`}</summary>
          <ul className="billlist">{bills.slice(FIRST).map(row)}</ul>
        </details>
      )}
    </>
  );
}

// A governor casts no votes; this is their record on the bills that reached them.
export function SignedAndVetoed({ desk }: { desk: Desk }) {
  return (
    <section className="part" id="desk">
      <h2 className="sub">Bills signed and vetoed</h2>
      <div className="stats">
        <div><b>{desk.signed.toLocaleString("en-US")}</b><span>signed</span></div>
        <div><b>{desk.vetoed.toLocaleString("en-US")}</b><span>vetoed{desk.overridden > 0 && `, ${desk.overridden} overridden`}</span></div>
      </div>
      <p className="soft small">Bills acted on from {longDate(desk.from)} to {longDate(desk.to)}, from the state’s bill history by way of Open States.</p>
      <Bills title="Latest vetoes" bills={desk.newest.vetoed} total={desk.vetoed} />
      <Bills title="Latest signed" bills={desk.newest.signed} total={desk.signed} />
    </section>
  );
}
