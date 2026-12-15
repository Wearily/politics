import { axisEstimate } from "../../lib/quiz";
import type { Axis, Bank, Profile } from "../../lib/quiz";

// How sure an estimate has to be before it is drawn as settled.
const CLEAR = 0.7;
const ANY = 0.05;

export function ProfileView(props: {
  bank: Bank; profile: Profile; important: string[]; answered: number; known: number; more: boolean;
  onDeeper: () => void; onRestart: () => void;
}) {
  const { bank, profile, important } = props;
  // Topics the person picked come first; otherwise the bank's order.
  const topics = [...bank.topics].sort((x, y) => Number(important.includes(y.id)) - Number(important.includes(x.id)));
  return (
    <main className="page">
      <p className="wordmark">Poltics</p>
      <h1 className="h" style={{ marginTop: "1.5rem" }}>Your profile</h1>
      <p className="summary">
        {props.answered} answers. {props.known} of {bank.axes.length} positions estimated.
      </p>
      {props.more && (
        <div className="actions">
          <button className="primary" onClick={props.onDeeper}>
            {props.known < bank.axes.length ? "Go deeper to fill in the rest" : "Keep sharpening"}
          </button>
        </div>
      )}
      <div className="key">
        <span><i /> From a direct answer</span>
        <span><i className="rough" /> Rough, from a broad answer</span>
      </div>

      {topics.map((topic) => (
        <section className="topicblock" key={topic.id}>
          <h2>{topic.name}{important.includes(topic.id) && <span>Matters most to you</span>}</h2>
          {bank.axes.filter((axis) => axis.topic === topic.id).map((axis) => (
            <AxisRow key={axis.id} axis={axis} profile={profile} />
          ))}
        </section>
      ))}

      <div className="notice">
        <h3>Compared with senators</h3>
        <p className="soft small">Not available yet. Senators’ positions are still being worked out from their votes.</p>
      </div>
      <p className="soft small">Your answers are stored only on this device.</p>
      <div className="quizfoot"><button className="textlink" onClick={() => { if (confirm("Erase your answers and start again?")) props.onRestart(); }}>Start over</button></div>
    </main>
  );
}

function AxisRow({ axis, profile }: { axis: Axis; profile: Profile }) {
  const estimate = axisEstimate(profile, axis.id);
  if (estimate.ignored) {
    return <div className="axis"><h3>{axis.name}</h3><p className="where none">You said this doesn’t matter to you.</p></div>;
  }
  if (estimate.certainty <= ANY) {
    return <div className="axis"><h3>{axis.name}</h3><p className="where none">Not asked yet.</p></div>;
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
