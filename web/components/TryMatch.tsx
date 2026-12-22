"use client";

import { useState } from "react";
import type { Axis } from "../lib/quiz";
import { agreement } from "../lib/method";
import { IssueIcon } from "./IssueIcon";

const STEPS = [-1, -0.5, 0, 0.5, 1];

// One real issue with two dots to move, to show what a match number means.
export function TryMatch({ axis }: { axis: Axis }) {
  const [you, setYou] = useState(1);
  const [them, setThem] = useState(3);
  const row = (name: string, value: number, set: (step: number) => void, hollow: boolean) => (
    <fieldset className="tryrow">
      <legend>{name}</legend>
      <div className="trysteps">
        {STEPS.map((_, step) => (
          <label key={step}>
            <input type="radio" name={name} checked={value === step} onChange={() => set(step)} aria-label={axis.anchors[step]} />
            <i className={hollow ? "hollow" : undefined} aria-hidden="true" />
          </label>
        ))}
      </div>
      <p className="small">{axis.anchors[value]}</p>
    </fieldset>
  );
  return (
    <div className="trymatch">
      <h3><IssueIcon axis={axis.id} />{axis.name}</h3>
      {row("You", you, setYou, true)}
      {row("A candidate", them, setThem, false)}
      <p className="tryscore" role="status"><b>{Math.round(agreement(STEPS[you], STEPS[them]) * 100)}%</b> <span className="soft">match on this issue</span></p>
    </div>
  );
}
