"use client";

import Link from "./Go";
import { useEffect, useState } from "react";
import { CORE, answered as count } from "../lib/store";

// The first thing to do depends on whether this browser already holds quiz answers.
export function HomeActions() {
  const [answered, setAnswered] = useState(0);
  useEffect(() => setAnswered(count()), []);
  if (answered >= CORE) {
    return (
      <>
        <p className="lede">Welcome back. Your {answered} answers are saved on this device.</p>
        <Link className="primary" href="/quiz">Your results</Link>
      </>
    );
  }
  return (
    <>
      <p className="lede">Thirteen questions, about three minutes. No sign-up, and your answers stay on this device.</p>
      <Link className="primary" href="/quiz">{answered > 0 ? "Carry on" : "Start"}</Link>
    </>
  );
}
