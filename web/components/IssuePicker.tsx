import { useState } from "react";
import { findIssues, isPicked, pickedAxes, setPicked } from "../lib/picks";
import type { Axis, Bank } from "../lib/quiz";
import { IssueIcon } from "./IssueIcon";

// Choosing what matters: an everyday concern, a whole topic, or one issue.
export function IssuePicker({ bank, important, onChange }: { bank: Bank; important: string[]; onChange: (important: string[]) => void }) {
  const [typed, setTyped] = useState("");
  const [open, setOpen] = useState<string[]>([]);
  const found = findIssues(bank, typed);
  const count = pickedAxes(bank, important).length;
  const set = (ids: string[], on: boolean) => onChange(setPicked(bank, important, ids, on));
  const one = (axis: Axis) => {
    const on = isPicked(important, axis);
    return <button key={axis.id} aria-pressed={on} onClick={() => set([axis.id], !on)}>{axis.name}</button>;
  };

  return (
    <div className="picker">
      <input type="search" value={typed} onChange={(event) => setTyped(event.target.value)} placeholder="Find an issue" aria-label="Find an issue" />
      {typed.trim() ? (
        <div className="chips small" role="group" aria-label="Issues found">
          {found.map(one)}
          {found.length === 0 && <p className="soft small">No issue by that name. Try another word.</p>}
        </div>
      ) : (
        <>
          <h2 className="sub">Everyday concerns</h2>
          <div className="chips" role="group" aria-label="Everyday concerns">
            {(bank.groups ?? []).map((group) => {
              const on = group.axes.every((id) => isPicked(important, bank.axes.find((axis) => axis.id === id)!));
              return <button key={group.id} aria-pressed={on} onClick={() => set(group.axes, !on)}>{group.name}</button>;
            })}
          </div>
          <h2 className="sub">Topics</h2>
          <ul className="picktopics">
            {bank.topics.map((topic) => {
              const axes = bank.axes.filter((axis) => axis.topic === topic.id);
              const on = axes.filter((axis) => isPicked(important, axis)).length;
              const shown = open.includes(topic.id);
              return (
                <li key={topic.id} className={shown ? "open" : undefined}>
                  <div className="pickhead">
                    <button className="picktopic" aria-pressed={on === axes.length ? true : on ? "mixed" : false} onClick={() => set(axes.map((axis) => axis.id), on < axes.length)}>
                      <IssueIcon axis={axes[0].id} /><span>{topic.name}</span>
                    </button>
                    <button className="pickmore" aria-expanded={shown} aria-label={`${shown ? "Hide" : "Show"} the ${axes.length} issues in ${topic.name}`}
                      onClick={() => setOpen(shown ? open.filter((id) => id !== topic.id) : [...open, topic.id])}>{on > 0 && on < axes.length ? `${on} of ${axes.length}` : `${axes.length} issues`}</button>
                  </div>
                  {shown && <div className="chips small" role="group" aria-label={topic.name}>{axes.map(one)}</div>}
                </li>
              );
            })}
          </ul>
        </>
      )}
      <p className="unseen" role="status">{count} {count === 1 ? "issue" : "issues"} picked</p>
    </div>
  );
}
