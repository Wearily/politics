// The quiz answers, kept in the browser and nowhere else.
import type { Answer } from "./quiz";

export const STORE = "poltics.quiz.v1";

export type Saved = {
  bankVersion: number;
  answers: [string, Answer][];
  important: string[];
  importanceDone: boolean;
  flips: Record<string, boolean>;   // question id -> statement B shown first
  view: "quiz" | "profile";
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

export function save(state: Saved): void {
  try { localStorage.setItem(STORE, JSON.stringify(state)); } catch { /* private mode */ }
}
