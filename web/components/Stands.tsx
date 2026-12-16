import { readFileSync } from "node:fs";
import path from "node:path";
import type { Axis } from "../lib/quiz";
import type { Stand, StandEvidence } from "../lib/data";
import { longDate } from "../lib/data";

// Where a candidate stands, issue by issue: what their votes and bills show,
// what they say, and the items each rests on. Wording comes from the same
// fixed scale the quiz uses, so nobody is described in looser terms than anyone else.

const GAP = 0.5;             // the same thresholds the matching code uses to flag a gap
const GAP_CONFIDENCE = 0.5;
const FIRM = 0.4;

const bank = (): { topics: { id: string; name: string }[]; axes: Axis[] } =>
  JSON.parse(readFileSync(path.join(process.cwd(), "public", "data", "bank.json"), "utf8"));

const anchor = (axis: Axis, value: number) => axis.anchors[Math.round((value + 1) * 2)];
const left = (value: number) => `${((value + 1) / 2) * 100}%`;
const lower = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);

export function Stands({ stands, trial }: { stands: Stand[]; trial: boolean }) {
  const { topics, axes } = bank();
  const byAxis = new Map(stands.map((stand) => [stand.axis, stand]));
  const groups = topics
    .map(({ id, name }) => ({ id, name, axes: axes.filter((axis) => axis.topic === id && byAxis.has(axis.id)) }))
    .filter((group) => group.axes.length);

  if (groups.length === 0) {
    return (
      <div className="notice">
        <h3>Where they stand</h3>
        <p className="soft small">Nothing on file yet. Positions are worked out from votes, bills and the candidate’s own words, and none have been read for this candidate.</p>
      </div>
    );
  }
  return (
    <section>
      <h2 className="sub">Where they stand</h2>
      <p className="soft small standkey">
        <span className="dot" aria-hidden="true" /> by votes and bills
        <span className="dot hollow" aria-hidden="true" /> by what they say
      </p>
      {trial && <p className="soft small">Trial run: only part of the record has been read so far, so some issues are missing.</p>}
      {groups.map((group) => (
        <div className="topicblock" key={group.id}>
          <h2>{group.name}</h2>
          {group.axes.map((axis) => <Row key={axis.id} axis={axis} stand={byAxis.get(axis.id)!} />)}
        </div>
      ))}
    </section>
  );
}

function Row({ axis, stand }: { axis: Axis; stand: Stand }) {
  const { record, stated } = stand;
  const gap = record && stated && Math.abs(record.value - stated.value) >= GAP
    && Math.min(record.confidence, stated.confidence) >= GAP_CONFIDENCE;
  const reported = stand.evidence.some((item) => item.kind === "stated" && item.reported);
  const says = reported ? "Reported position" : "Says";
  return (
    <div className="axis">
      <h3>{axis.name}{gap && <span className="tag">Record and words differ</span>}</h3>
      {record && <p className="where">{record.confidence >= FIRM ? anchor(axis, record.value) : `Leans: ${lower(anchor(axis, record.value))}`}</p>}
      {stated && (!record || anchor(axis, stated.value) !== anchor(axis, record.value)) && (
        <p className={record ? "how" : "where"}>{says}: {lower(anchor(axis, stated.value))}</p>
      )}
      <div className="rail" role="img" aria-label={[record && `By record: ${anchor(axis, record.value)}`, stated && `${says}: ${anchor(axis, stated.value)}`].filter(Boolean).join(". ")}>
        {[0, 25, 50, 75, 100].map((tick) => <span className="tick" key={tick} style={{ left: `${tick}%` }} />)}
        {stated && <span className="mark rough" style={{ left: left(stated.value) }} />}
        {record && <span className="mark" style={{ left: left(record.value) }} />}
      </div>
      <div className="poles"><span>{axis.a}</span><span>{axis.b}</span></div>
      <details className="basis">
        <summary>
          {[record && `${record.count} ${record.count === 1 ? "vote or bill" : "votes and bills"}`,
            stated && `${stated.count} ${reported ? "reported" : "own"} ${stated.count === 1 ? "statement" : "statements"}`].filter(Boolean).join(" · ")}
        </summary>
        <ul>{stand.evidence.map((item, index) => <Item key={index} item={item} />)}</ul>
        {record && record.count > stand.evidence.filter((item) => item.kind === "record").length && <p className="soft small">Newest shown.</p>}
      </details>
    </div>
  );
}

const ACTION: Record<string, string> = { sponsorship: "Sponsored", cosponsorship: "Co-sponsored" };

function Item({ item }: { item: StandEvidence }) {
  if (item.type === "passage") {
    return (
      <li>
        <span>“{item.quote}”</span>
        <span className="soft small"> {item.reported ? "As reported on Wikipedia, not their own words" : "Their campaign site"}{item.url && <> · <a href={item.url}>Source</a></>}</span>
      </li>
    );
  }
  const action = item.type === "vote" ? (item.vote === "yea" ? "Voted yes" : "Voted no") : ACTION[item.type];
  return (
    <li>
      <span>{action}: {item.title ?? item.bill ?? "untitled measure"}</span>
      <span className="soft small"> {[item.title && item.bill, item.date && longDate(item.date)].filter(Boolean).join(" · ")}{item.url && <> · <a href={item.url}>Source</a></>}</span>
    </li>
  );
}
