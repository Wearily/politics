"use client";

import { useState } from "react";
import { at } from "../lib/base";
import { longDate } from "../lib/format";
import type { Vote } from "../lib/data";
import { Lines } from "./Wait";

const PARTY_PLURAL: Record<string, string> = { DEM: "Democrats", REP: "Republicans", IND: "Independents" };
const VOTE_KIND: Record<string, string> = { passage: "Vote to pass", cloture: "Vote to end debate", amendment: "Vote on an amendment" };
const SHOWN = 5;

// The page ships the first few votes; the rest are read from the person's data file when asked for,
// so a long record does not weigh down every page.
export function VoteList({ title, votes, total, person, list, empty }: { title: string; votes: Vote[]; total: number; person: number; list: "breaks" | "recent"; empty: string }) {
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

function VoteRow({ vote }: { vote: Vote }) {
  const yes = vote.vote === "yea";
  return (
    <li>
      <details>
        <summary>
          <span className={`mark2 ${yes ? "yes" : "no"}`} aria-hidden="true">{yes ? "✓" : "✕"}</span>
          <span>
            <span className="votetitle">{vote.amendment?.purpose ?? vote.title ?? vote.question}</span>
            <span className="soft small votemeta">
              Voted {yes ? "yes" : "no"} · {longDate(vote.date)}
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
            ? <p className="small"><span className="soft">Official summary{vote.type === "amendment" && " of the whole bill"}: </span>{vote.summary}</p>
            : <p className="small soft">{vote.chamber === "Senate" || vote.chamber === "House" ? "No official summary for this measure." : "State bills have no official summary. The title above is the legislature’s own description; the bill is linked below."}</p>}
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
            {vote.bill_source && <a href={vote.bill_source}>Bill</a>}
          </p>
        </div>
      </details>
    </li>
  );
}
