import { useEffect, useState } from "react";
import Link from "../../components/Go";
import { loadBallot, saveBallot } from "../../lib/ballot";
import type { SavedBallot } from "../../lib/ballot";
import { page } from "../../lib/base";
import { axisEstimate } from "../../lib/quiz";
import type { Answer, Axis, Bank, Profile } from "../../lib/quiz";
import { isPicked, pickedTopics, singles } from "../../lib/picks";
import { byImportance, topicViews } from "../../lib/results";
import type { Side, TopicView } from "../../lib/results";
import { BeliefMap } from "../../components/BeliefMap";
import { IssueIcon } from "../../components/IssueIcon";
import { ShareResults } from "../../components/ShareResults";
import { TopBar } from "../../components/TopBar";
import { WhereYouVote } from "../../components/WhereYouVote";

// How sure an estimate has to be before it is drawn as settled.
const CLEAR = 0.7;
const ANY = 0.05;

export function ProfileView(props: {
  bank: Bank; profile: Profile; important: string[]; answers: [string, Answer][]; known: number; more: boolean;
  onDeeper: () => void; onAbout: (id: string) => void; onPick: () => void; onRestart: () => void;
}) {
  const { bank, profile, important, answers } = props;
  const [sharing, setSharing] = useState(false);
  const views = topicViews(bank, answers);
  const topics = pickedTopics(bank, important);
  const issues = singles(bank, important);
  return (
    <main className="page wide results">
      <TopBar />
      <h1 className="h" style={{ marginTop: "1.5rem" }}>Your results</h1>
      <p className="summary">
        {answers.length} answers. {props.known} of {bank.axes.length} issues filled in. <a href="#closest">See the candidates closest to you</a>
      </p>
      <div className="sharebuttons">
        <button className="primary" aria-expanded={sharing} onClick={() => setSharing(!sharing)}>{sharing ? "Close summary" : "Share your results"}</button>
        {props.more && (
          <button className="secondary" onClick={props.onDeeper}>
            {props.known < bank.axes.length ? "Answer more to fill in the rest" : "Keep sharpening"}
          </button>
        )}
        <button className="secondary" onClick={props.onPick}>{important.length ? "Change what matters" : "Pick what matters"}</button>
      </div>
      {sharing && <ShareResults views={views} important={topics} />}

      {issues.length > 0 && (
        <section className="topiccard yourissues">
          <h2>Issues you picked</h2>
          <div className="axes">{issues.map((axis) => <AxisRow key={axis.id} axis={axis} profile={profile} onAsk={() => props.onAbout(axis.id)} />)}</div>
        </section>
      )}

      <div className="topicgrid">
        {byImportance(bank.topics, topics).map((topic) => (
          <TopicCard key={topic.id} id={topic.id} name={topic.name} view={views.find((view) => view.id === topic.id)}
            axes={bank.axes.filter((axis) => axis.topic === topic.id)} profile={profile} important={important} matters={topics.includes(topic.id)} onAsk={() => props.onAbout(topic.id)} />
        ))}
      </div>
      <Firmest bank={bank} profile={profile} answers={answers} />

      <YourRaces />
      <div id="closest"><BeliefMap bank={bank} profile={profile} /></div>
      <p className="soft small">Your answers are stored only on this device.</p>
      <div className="quizfoot"><button className="textlink" onClick={() => { if (confirm("Erase your answers and start again?")) props.onRestart(); }}>Start over</button></div>
    </main>
  );
}

// The way from the answers to the names on the reader's own ballot.
function YourRaces() {
  const [ballot, setBallot] = useState<SavedBallot | null>(null);
  useEffect(() => setBallot(loadBallot()), []);
  return (
    <section className="yourraces" id="your-races">
      <h2 className="sub">Your races</h2>
      {ballot ? (
        <>
          <p className="soft small">See your match with each candidate in the {ballot.races.length === 1 ? "race" : `${ballot.races.length} races`} where you vote.</p>
          <div className="actions"><Link className="primary" href="/ballot">See my ballot</Link></div>
        </>
      ) : <WhereYouVote action="Show my ballot" done={(found) => { saveBallot(found); window.location.assign(page("/ballot")); }} />}
    </section>
  );
}

const SAID: Record<Side, string> = {
  much: "Much closer to your view", somewhat: "Somewhat closer to your view", between: "You are in between", neither: "Neither one fits you",
  not_sure: "You were not sure", dont_care: "Doesn’t matter to you",
};

// One topic: the statement picked, with the finer issues folded underneath.
function TopicCard({ id, name, view, axes, profile, important, matters, onAsk }: {
  id: string; name: string; view: TopicView | undefined; axes: Axis[]; profile: Profile; important: string[]; matters: boolean; onAsk: () => void;
}) {
  const known = axes.filter((axis) => axisEstimate(profile, axis.id).certainty > ANY).length;
  return (
    <section className="topiccard" id={`topic-${id}`}>
      <h2><IssueIcon axis={axes[0].id} /> {name}{matters && <span className="tag">Matters most</span>}</h2>
      {view && <p className="small soft">{SAID[view.side]}</p>}
      {view?.text && <p className="said">{view.text}</p>}
      {view && !view.text && <ul className="both">{view.both.map((text) => <li key={text}>{text}</li>)}</ul>}
      <details>
        <summary>{known} of {axes.length} {axes.length === 1 ? "issue" : "issues"} filled in</summary>
        <div className="key">
          <span><i /> Direct answer</span>
          <span><i className="rough" /> Rough, from a broad answer</span>
        </div>
        <div className="axes">{[...axes].sort((x, y) => Number(isPicked(important, y)) - Number(isPicked(important, x))).map((axis) => <AxisRow key={axis.id} axis={axis} profile={profile} />)}</div>
      </details>
      {known < axes.length && <button className="textlink askmore" aria-label={`Answer more on ${name}`} onClick={onAsk}>Answer more</button>}
    </section>
  );
}

// The specific positions held most firmly, once questions past the broad
// ones have asked about them. Nothing here is a label.
const FIRM = 0.75;
const SHOWN = 6;

function Firmest({ bank, profile, answers }: { bank: Bank; profile: Profile; answers: [string, Answer][] }) {
  const given = new Set(answers.map(([id]) => id));
  const asked = new Set(bank.questions.filter((question) => !question.core && given.has(question.id)).flatMap((question) => Object.keys(question.axes)));
  const firm = bank.axes.filter((axis) => asked.has(axis.id))
    .map((axis) => ({ axis, estimate: axisEstimate(profile, axis.id) }))
    .filter(({ estimate }) => !estimate.ignored && estimate.certainty >= CLEAR && Math.abs(estimate.mean) >= FIRM)
    .sort((x, y) => Math.abs(y.estimate.mean) - Math.abs(x.estimate.mean)).slice(0, SHOWN);
  if (!firm.length) return null;
  return (
    <section>
      <h2 className="sub">Where you stand most firmly</h2>
      <ul className="firmest">
        {firm.map(({ axis, estimate }) => (
          <li key={axis.id}><span>{axis.name}</span>{axis.anchors[Math.round((estimate.mean + 1) * 2)]}</li>
        ))}
      </ul>
    </section>
  );
}

function AxisRow({ axis, profile, onAsk }: { axis: Axis; profile: Profile; onAsk?: () => void }) {
  const estimate = axisEstimate(profile, axis.id);
  if (estimate.ignored) {
    return <div className="axis"><h3>{axis.name}</h3><p className="where none">You said this doesn’t matter to you.</p></div>;
  }
  if (estimate.certainty <= ANY) {
    return <div className="axis"><h3>{axis.name}</h3><p className="where none">Not asked yet.{onAsk && <> <button className="textlink" onClick={onAsk}>Answer now</button></>}</p></div>;
  }
  const clear = estimate.certainty >= CLEAR;
  const place = (value: number) => `${((Math.max(-1, Math.min(1, value)) + 1) / 2) * 100}%`;
  const spread = 0.67 * Math.sqrt(estimate.variance);        // the middle half of where the person likely sits
  const low = Math.max(-1, estimate.mean - spread), high = Math.min(1, estimate.mean + spread);
  const anchor = axis.anchors[Math.round((estimate.mean + 1) * 2)];
  return (
    <div className="axis">
      <h3>{axis.name}</h3>
      <p className="where">{clear ? anchor : `Probably: ${anchor.charAt(0).toLowerCase()}${anchor.slice(1)}`}</p>
      <div className="rail" role="img" aria-label={`${clear ? "From a direct answer" : "Rough estimate"}: ${anchor}`}>
        {[-1, -0.5, 0, 0.5, 1].map((tick) => <span key={tick} className="tick" style={{ left: place(tick) }} />)}
        {!clear && <span className="range" style={{ left: place(low), width: `calc(${place(high)} - ${place(low)})` }} />}
        <span className={`mark${clear ? "" : " rough"}`} style={{ left: place(estimate.mean) }} />
      </div>
      <div className="poles"><span>{axis.a}</span><span>{axis.b}</span></div>
    </div>
  );
}
