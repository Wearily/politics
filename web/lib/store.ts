// The quiz answers, kept in the browser and nowhere else.
import type { Answer } from "./quiz";

export const STORE = "poltics.quiz.v1";

export type Saved = {
  bankVersion: number;
  answers: [string, Answer][];
  important: string[];              // what matters most: topic and issue ids (lib/picks.ts)
  importanceDone: boolean;
  flips: Record<string, boolean>;   // question id -> statement B shown first
  view: "quiz" | "profile";
  focus?: { from: number; on?: string[] } | null;   // asking about certain issues, since this many answers: `on`, or whatever was picked
  placing?: boolean;                // still to be asked where they vote
};

export const fresh = (bankVersion: number): Saved =>
  ({ bankVersion, answers: [], important: [], importanceDone: false, flips: {}, view: "quiz" });

export function load(bankVersion: number): Saved {
  try {
    const stored = JSON.parse(localStorage.getItem(STORE) ?? "null") as Saved | null;
    if (stored && stored.bankVersion === bankVersion) return stored;
  } catch { /* unreadable storage: start over */ }
  return fresh(bankVersion);
}

// How many questions this browser has answered, without needing the questions.
export function answered(): number {
  try { return (JSON.parse(localStorage.getItem(STORE) ?? "null")?.answers ?? []).length; } catch { return 0; }
}

export const CORE = 13;    // the opening questions; a match needs all of them (tested against the bank)

// Run before the page is first drawn, so room can be left for results that
// load a moment later (see "Room for what loads late" in globals.css).
export const MARK_QUIZ = `try{if(JSON.parse(localStorage.getItem("${STORE}")).answers.length>=${CORE})document.documentElement.dataset.quiz="done"}catch(e){}`;

export function save(state: Saved): void {
  try { localStorage.setItem(STORE, JSON.stringify(state)); } catch { /* private mode */ }
}
