"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { STORE } from "../lib/store";

const CORE = 13;

// The first thing to do depends on whether this browser already holds quiz answers.
export function HomeActions() {
  const [answered, setAnswered] = useState(0);
  useEffect(() => {
    try { setAnswered((JSON.parse(localStorage.getItem(STORE) ?? "null")?.answers ?? []).length); } catch { /* no storage */ }
  }, []);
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
