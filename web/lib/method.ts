// The numbers the "How this works" page quotes from the scoring code in
// engine/ and pipeline/. lib/method.test.ts fails when either side changes alone.
export const ACTIONS = [
  { key: "sponsorship", label: "Leads a bill", weight: 1.5 },
  { key: "cosponsorship", label: "Signs on to a bill", weight: 1.2 },
  { key: "yea", label: "Votes yes", weight: 1.0 },
  { key: "nay", label: "Votes no", weight: 0.6 },
] as const;
export const PARTY_BREAK = 1.5;        // a vote against their own party
export const NO_REACH = 0.5;           // how far a no vote places someone on the other side
export const DEBATE_WEIGHT = 0.5;      // a vote to end debate, next to one on passage
export const RECORD_HALVES = 6;        // years until a vote counts half
export const STATED_HALVES = 2;        // years until a statement counts half

// Two positions on one issue, each from -1 to 1: 1 when they are the same, 0 at opposite ends.
export const agreement = (a: number, b: number) => 1 - Math.abs(a - b) / 2;
