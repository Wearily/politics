// Estimating a person's position from quiz answers and choosing what to ask
// next. A line-for-line port of engine/quiz.py; lib/quiz.test.ts checks that
// both reach the same numbers. See docs/2-quiz-and-matching.md, 2.3 and 2.4.

export type Topic = { id: string; name: string };
export type Axis = {
  id: string; topic: string; name: string; a: string; b: string; anchors: string[];
  levels?: string[];              // the offices where it is decided: federal, state, local
  tags?: string[];                // other words for it, for search
};
export type Group = { id: string; name: string; axes: string[] };      // an everyday concern that cuts across topics
export type Question = {
  id: string; topic: string; core: boolean; a: string; b: string;
  axes: Record<string, number>;   // 1: statement a sits at the axis's pole a; -1: at pole b
  span?: [number, number];        // a "how far" question: where its two statements sit on the axis
};
export type Bank = { version: number; topics: Topic[]; groups?: Group[]; axes: Axis[]; questions: Question[] };

// An issue that matters in one race only: a scale and the question that asks about it.
export type RaceIssue = { axis: Axis; question: Question; why: string; sources: string[] };

// The bank as one race sees it: the national scales plus that race's own.
// The general quiz and a person's national profile never use this.
export function withRaceIssues(bank: Bank, issues: RaceIssue[] | undefined): Bank {
  if (!issues?.length) return bank;
  return {
    ...bank,
    topics: [...bank.topics, { id: "race", name: "In this race" }],
    axes: [...bank.axes, ...issues.map((issue) => issue.axis)],
    questions: [...bank.questions, ...issues.map((issue) => issue.question)],
  };
}

export const PRIOR_VARIANCE = 2.0;
const NOISE_SHARP = 0.25;
const NOISE_BROAD = 0.35;
const NOISE_NARROW = 0.12;
const NARROW_READY = 0.45;
const NARROW_REACH = 0.2;
const ASSUMED_LINK = 0.3;
export const IMPORTANT = 3.0;
export const NORMAL = 1.0;

export const ANSWERS = { strong_a: -1.0, a: -0.5, between: 0.0, b: 0.5, strong_b: 1.0 } as const;
export type Answer = keyof typeof ANSWERS | "not_sure" | "dont_care" | "neither";
// "Neither": both statements turned down. Read as the midpoint with extra
// doubt, since the person may hold a view the pair does not offer.
const NOISE_NEITHER = 0.75;

export type Profile = {
  order: string[];
  index: Map<string, number>;
  mean: number[];
  cov: number[][];
  importance: Record<string, number>;   // topic or axis id -> weight
  ignored: Set<string>;
  asked: string[];
};

export type AxisEstimate = { mean: number; variance: number; ignored: boolean; certainty: number };

function assumedLinks(bank: Bank): Map<string, number> {
  const links = new Map<string, number>();
  for (const question of bank.questions) {
    if (!question.core) continue;
    const loadings = Object.entries(question.axes);
    for (const [axisI, signI] of loadings) {
      for (const [axisJ, signJ] of loadings) {
        if (axisI !== axisJ) links.set(`${axisI}|${axisJ}`, ASSUMED_LINK * signI * signJ);
      }
    }
  }
  return links;
}

export function start(bank: Bank, importance: Record<string, number> = {}): Profile {
  const order = bank.axes.map((axis) => axis.id);
  const links = assumedLinks(bank);
  const cov = order.map((a, i) =>
    order.map((b, j) => (i === j ? PRIOR_VARIANCE : PRIOR_VARIANCE * (links.get(`${a}|${b}`) ?? 0))));
  return {
    order, index: new Map(order.map((id, i) => [id, i])), mean: order.map(() => 0), cov,
    importance: { ...importance }, ignored: new Set(), asked: [],
  };
}

export function axisEstimate(profile: Profile, axisId: string): AxisEstimate {
  const i = profile.index.get(axisId)!;
  const ignored = profile.ignored.has(axisId);
  const variance = profile.cov[i][i];
  return {
    mean: Math.max(-1, Math.min(1, profile.mean[i])), variance, ignored,
    certainty: ignored ? 0 : Math.max(0, 1 - variance / PRIOR_VARIANCE),
  };
}

// How much an issue matters to the person: picked by itself, or through its topic.
export const weightOf = (profile: Profile, axisId: string, topic: string): number =>
  profile.importance[axisId] ?? profile.importance[topic] ?? NORMAL;

// What a question measures: one axis, or the average of several. Signed so
// that statement A reads as -1.
function readingWeights(profile: Profile, question: Question): number[] {
  const h = profile.order.map(() => 0);
  const loadings = Object.entries(question.axes);
  for (const [axisId, loading] of loadings) h[profile.index.get(axisId)!] = loading / loadings.length;
  return h;
}

function gain(profile: Profile, question: Question, h: number[]): [number[], number] {
  const used = h.flatMap((value, j) => (value ? [j] : []));
  const covH = profile.cov.map((row) => {
    let sum = 0;
    for (const j of used) sum += row[j] * h[j];
    return sum;
  });
  let variance = 0;
  for (let i = 0; i < h.length; i++) if (h[i]) variance += h[i] * covH[i];
  return [covH, variance + (question.core ? NOISE_BROAD : question.span ? NOISE_NARROW : NOISE_SHARP)];
}

export function recordAnswer(profile: Profile, question: Question, answer: Answer): void {
  profile.asked.push(question.id);
  if (answer === "not_sure") return;
  if (answer === "dont_care") {
    for (const axisId of Object.keys(question.axes)) profile.ignored.add(axisId);
    return;
  }
  const h = readingWeights(profile, question);
  const [covH, sure] = gain(profile, question, h);
  const readingVariance = answer === "neither" ? sure + NOISE_NEITHER : sure;
  let expected = 0;
  for (let i = 0; i < h.length; i++) if (h[i]) expected += h[i] * profile.mean[i];
  const [low, high] = question.span ?? [-1, 1];
  const surprise = (low + high) / 2 + ((answer === "neither" ? 0 : ANSWERS[answer]) * (high - low)) / 2 - expected;
  const n = profile.order.length;
  for (let i = 0; i < n; i++) {
    const k = covH[i] / readingVariance;
    profile.mean[i] += k * surprise;
    const row = profile.cov[i];
    for (let j = 0; j < n; j++) row[j] -= k * covH[j];
  }
}

// Value of asking a question: the uncertainty it is expected to remove,
// counting each axis by how much it matters to the person.
// With `spread` (how much a race's candidates differ on each axis) it becomes
// the race-quiz score: an axis the candidates agree on counts for nothing.
function score(profile: Profile, question: Question, topicOf: Map<string, string>,
               spread?: Record<string, number>): number {
  const [covH, readingVariance] = gain(profile, question, readingWeights(profile, question));
  let total = 0;
  for (let i = 0; i < profile.order.length; i++) {
    const axisId = profile.order[i];
    if (profile.ignored.has(axisId)) continue;
    let weight = weightOf(profile, axisId, topicOf.get(axisId)!);
    if (spread) weight *= spread[axisId] ?? 0;
    total += (weight * covH[i] ** 2) / readingVariance;
  }
  return total;
}

// A "how far" question waits until the person's general position on its axis
// is known and lies near the two positions it compares.
function readyToNarrow(profile: Profile, question: Question): boolean {
  const estimate = axisEstimate(profile, Object.keys(question.axes)[0]);
  const [low, high] = question.span!;
  return estimate.variance <= NARROW_READY && low - NARROW_REACH <= estimate.mean && estimate.mean <= high + NARROW_REACH;
}

export function coreQuestions(bank: Bank): Question[] {
  return bank.questions.filter((question) => question.core);
}

// The best unasked non-core question, or null when nothing is worth asking.
// `only` limits it to questions about certain issues.
export function nextQuestion(profile: Profile, bank: Bank, minimumScore = 0.02,
                             spread?: Record<string, number>, only?: Set<string>): Question | null {
  const topicOf = new Map(bank.axes.map((axis) => [axis.id, axis.topic]));
  const asked = new Set(profile.asked);
  let best: Question | null = null;
  let bestScore = -Infinity;
  for (const question of bank.questions) {
    if (question.core || asked.has(question.id)) continue;
    if (Object.keys(question.axes).every((axisId) => profile.ignored.has(axisId))) continue;
    if (only && !Object.keys(question.axes).some((axisId) => only.has(axisId))) continue;
    if (question.span && !readyToNarrow(profile, question)) continue;
    const value = score(profile, question, topicOf, spread);
    if (best === null || value > bestScore + 1e-9) { best = question; bestScore = value; }
  }
  return best !== null && bestScore >= minimumScore ? best : null;
}

// Rebuilds a profile from a list of answers, so going back is just dropping
// the last answer. Importance only affects which question is asked next.
export function replay(bank: Bank, answers: [string, Answer][], importance: Record<string, number> = {}): Profile {
  const byId = new Map(bank.questions.map((question) => [question.id, question]));
  const profile = start(bank, importance);
  for (const [questionId, answer] of answers) {
    const question = byId.get(questionId);
    if (question) recordAnswer(profile, question, answer);
  }
  return profile;
}
