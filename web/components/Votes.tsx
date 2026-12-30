"use client";

import { useEffect, useState } from "react";
import { at } from "../lib/base";
import { longDate } from "../lib/format";
import type { Vote, VoteReason, VoteReasons } from "../lib/data";
import { Lines } from "./Wait";

const PARTY_PLURAL: Record<string, string> = { DEM: "Democrats", REP: "Republicans", IND: "Independents" };
const VOTE_KIND: Record<string, string> = { passage: "Vote to pass", against: "Vote to kill the bill", cloture: "Vote to end debate", amendment: "Vote on an amendment" };
const SHOWN = 5;

// The page ships the first few votes; the rest are read from the person's data file when asked for,
// so a long record does not weigh down every page.
export function VoteList({ title, votes, total, person, list, empty }: { title: string; votes: Vote[]; total: number; person: number; list: "explained" | "breaks" | "recent"; empty: string }) {
  const [rest, setRest] = useState<Vote[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = () => {
    if (rest) return;
    fetch(at(`/data/candidate/${person}.json`)).then((r) => r.json())
      .then((file) => setRest((file.record?.[list] ?? []).slice(SHOWN)))
      .catch(() => setFailed(true));
  };
  return (
    <section>
      <h3 className="listhead">{title}</h3>
      {votes.length === 0 && <p className="soft small">{empty}</p>}
      <ul className="votes">{votes.map((vote, index) => <VoteRow key={index} vote={vote} />)}</ul>
      {total > SHOWN && (
        <details className="more" onToggle={(event) => event.currentTarget.open && load()}>
          <summary>Show {total - SHOWN} more</summary>
          {failed && <p className="soft small">Could not load the rest. Try again in a moment.</p>}
          {!rest && !failed && <Lines rows={6} />}
          {rest && <ul className="votes">{rest.map((vote, index) => <VoteRow key={index} vote={vote} />)}</ul>}
        </details>
      )}
    </section>
  );
}

const ANSWER = { yea: "yes", nay: "no" };

function Side({ title, reasons }: { title: string; reasons: VoteReason[] }) {
  return (
    <div>
      <h4>{title}</h4>
      {reasons.length === 0 && <p className="soft">Nobody who voted this way spoke in the debate on file.</p>}
      <ul>
        {reasons.map((reason) => (
          <li key={reason.point}>
            {reason.point}
            {reason.quotes.map((quote) => (
              <blockquote key={quote.text}>“{quote.text}” <a href={quote.url}>{quote.name}</a> <span className="soft">{quote.party}-{quote.state}</span></blockquote>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}

// What the two sides said, read from the vote's own file once the row is opened.
function Reasons({ file }: { file: string }) {
  const [reasons, setReasons] = useState<VoteReasons | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let left = false;
    fetch(at(`/data/votes/${file}.json`)).then((r) => r.json())
      .then((found) => left || setReasons(found)).catch(() => left || setFailed(true));
    return () => { left = true; };
  }, [file]);
  if (failed) return <p className="small soft">Could not load the debate. Try again in a moment.</p>;
  if (!reasons) return <Lines rows={4} />;
  return (
    <div className="why small">
      <p>{reasons.about} <span className="tag ai">AI summary</span></p>
      <div className="sides">
        <Side title="Reasons given for yes" reasons={reasons.yes} />
        <Side title="Reasons given for no" reasons={reasons.no} />
      </div>
      <p className="soft">Arguments members made in the debate, not proof of why any one person voted. {reasons.debate[0] && <a href={reasons.debate[0]}>Full debate</a>}</p>
    </div>
  );
}

function VoteRow({ vote }: { vote: Vote }) {
  const yes = vote.vote === "yea";
  const forIt = yes !== (vote.type === "against");
  const [opened, setOpened] = useState(false);
  const hint = vote.headline ?? (vote.changed ? "Changed before this vote" : null);
  return (
    <li>
      <details onToggle={(event) => event.currentTarget.open && setOpened(true)}>
        <summary>
          <span className={`mark2 ${forIt ? "yes" : "no"}`} aria-hidden="true">{forIt ? "✓" : "✕"}</span>
          <span>
            <span className="votetitle">{vote.amendment?.purpose ?? vote.title ?? vote.question}</span>
            {hint && <span className="small votehint">{hint}</span>}
            <span className="soft small votemeta">
              {vote.type === "against" ? (yes ? "Voted to kill it" : "Voted against killing it") : `Voted ${yes ? "yes" : "no"}`} · {longDate(vote.date)}
              {vote.broke_with_party && <span className="tag">Broke with party</span>}
              {vote.amendment?.own && <span className="tag">Their amendment</span>}
            </span>
          </span>
        </summary>
        <div className="context">
          <p className="small"><b>{VOTE_KIND[vote.type] ?? "Vote"}</b>{vote.question && vote.chamber !== "Senate" && vote.chamber !== "House" && ` · ${vote.question}`}{vote.bill && ` · ${vote.bill}`}{vote.area && ` · ${vote.area}`}</p>
          {vote.amendment && (
            <p className="small">
              <span className="soft">Amendment{vote.amendment.label && ` (${vote.amendment.label})`}: </span>
              {vote.amendment.purpose ?? "No statement of purpose on file."}
              {vote.amendment.sponsor && <span className="soft"> Offered by {vote.amendment.sponsor}.</span>}
            </p>
          )}
          {vote.amendment && vote.title && <p className="small"><span className="soft">To the bill: </span>{vote.title}</p>}
          {vote.type === "amendment" && !vote.amendment && <p className="small soft">What this amendment did is not on file.</p>}
          {vote.file && opened && <Reasons file={vote.file} />}
          {vote.others && (
            <div className="small">
              <p className="soft">Their other votes on this</p>
              <ul className="othervotes">
                {vote.others.map((other) => (
                  <li key={other.date + other.bill + other.type}>
                    <b>{ANSWER[other.vote]}</b> {longDate(other.date)}, {other.type === "cloture" ? "to end debate on" : "to pass"} {other.bill}
                    {other.title && other.title !== vote.title && ` (${other.title})`}
                    {other.yeas !== null && other.nays !== null && <span className="soft"> {other.yeas}–{other.nays}</span>}
                    {other.source && <> <a href={other.source}>Roll call</a></>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {vote.changed && (
            <div className="small billsum">
              <p><b>The bill changed before this vote.</b> The summary below describes an earlier version.{vote.changed.replaced && " Most of its sections are new or renamed."}</p>
              {vote.changed.added.length > 0 && (
                <>
                  <p className="soft">Section headings not in that version:</p>
                  <ul>{vote.changed.added.map((line) => <li key={line}>{line}</li>)}{vote.changed.more > 0 && <li className="soft">and {vote.changed.more} more</li>}</ul>
                </>
              )}
              <p><a href={vote.changed.text}>Text voted on</a></p>
            </div>
          )}
          {vote.plain ? (
            <div className="billsum small">
              <p><span className="soft">What {vote.type === "amendment" ? "the whole bill" : "it"} does </span><span className="tag ai">AI summary</span></p>
              {vote.plain.kind === "package" && <p className="soft">A package of unrelated measures in one vote, so a yes or no says little about any single part.</p>}
              {vote.plain.kind === "not_policy" && <p className="soft">Takes no side on a policy question (a naming, a commemoration or a procedure).</p>}
              {vote.plain.partial && <p className="soft">A very long bill: these are its largest parts as far as the reader got, not all of it.</p>}
              <ul>{vote.plain.does.map((line) => <li key={line}>{line}</li>)}</ul>
              {vote.plain.also.length > 0 && (
                <>
                  <p className="soft">Also in the bill, apart from its main purpose:</p>
                  <ul>{vote.plain.also.map((line) => <li key={line}>{line}</li>)}</ul>
                </>
              )}
            </div>
          ) : vote.summary
            ? <p className="small"><span className="soft">{vote.chamber === "Senate" || vote.chamber === "House" ? "Official summary" : "The bill’s own summary, often written by its sponsor"}{vote.type === "amendment" && " of the whole bill"}: </span>{vote.summary}</p>
            : <p className="small soft">{vote.chamber === "Senate" || vote.chamber === "House" ? "No official summary for this measure." : "No official summary on file. The title above is the legislature’s own description; the bill is linked below."}</p>}
          <p className="small">
            <span className="soft">{vote.chamber} result: </span>{vote.result ?? "not recorded"}
            {vote.yeas !== null && vote.nays !== null && `, ${vote.yeas} yes to ${vote.nays} no`}
          </p>
          {vote.split && (
            <p className="small soft">
              {Object.entries(vote.split).map(([party, count]) => `${PARTY_PLURAL[party] ?? party} ${count.yea}–${count.nay}`).join(" · ")}
            </p>
          )}
          <p className="small links">
            {vote.source && <a href={vote.source}>Roll call</a>}
            {vote.spoke && <a href={vote.spoke}>They spoke in this debate</a>}
            {vote.bill_source && <a href={vote.bill_source}>Bill</a>}
          </p>
        </div>
      </details>
    </li>
  );
}
