import type { StandEvidence } from "../lib/data";
import { longDate } from "../lib/format";

// One thing a position rests on: a vote, a bill, or a quote, with its source.

const ACTION: Record<string, string> = { sponsorship: "Sponsored", cosponsorship: "Co-sponsored", signature: "Signed as governor", veto: "Vetoed as governor" };
const VOTED: Record<string, string> = { yea: "Voted yes", nay: "Voted no", kill: "Voted to kill", keep: "Voted against killing" };

export function StandItem({ item }: { item: StandEvidence }) {
  if (item.type === "passage") {
    return (
      <li>
        <span>“{item.quote}”</span>
        <span className="soft small"> {item.reported ? "As reported on Wikipedia, not their own words" : item.floor ? `Said on the floor of Congress${item.date ? `, ${longDate(item.date)}` : ""}` : "Their campaign site"}{item.url && <> · <a href={item.url}>Source</a></>}</span>
      </li>
    );
  }
  const action = item.type === "vote" ? VOTED[item.vote ?? "nay"] : ACTION[item.type];
  return (
    <li>
      <span>{action}: {item.title ?? item.bill ?? "untitled measure"}</span>
      <span className="soft small"> {[item.title && item.bill, item.date && longDate(item.date)].filter(Boolean).join(" · ")}{item.url && <> · <a href={item.url}>Source</a></>}</span>
    </li>
  );
}
