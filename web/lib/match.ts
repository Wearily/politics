// Comparing a person with a candidate. A port of engine/match.py, checked
// against it in lib/quiz.test.ts. See docs/2-quiz-and-matching.md, 2.6.
import { NORMAL, axisEstimate } from "./quiz.ts";
import type { Bank, Profile } from "./quiz.ts";

const RECORD_MIN_CONFIDENCE = 0.5;   // below this the stated position is used instead
export const LIMITED_COVERAGE = 0.5;        // below this the match is labeled "limited information"
export const MIN_COMPARED = 3;               // with fewer issues in common than this, no percentage is shown
const ONE_SIDED = 0.15;              // race-quiz weight of an axis only one candidate has a position on      // below this no percentage is shown

// One candidate: axis id -> [value, confidence] for what they did and what they say.
export type AxisData = { record?: [number, number]; stated?: [number, number] };
export type Positions = Record<string, AxisData>;
export type AxisPosition = { value: number; confidence: number; kind: "record" | "stated" };
export type TopicMatch = { score: number | null; coverage: number };
export type Match = {
  score: number | null; coverage: number; limited: boolean;
  topics: Record<string, TopicMatch>; usedRecord: number; usedStated: number;
};

// Record where it exists with enough confidence, otherwise stated.
export function effectivePosition(data: AxisData | undefined): AxisPosition | null {
  if (!data) return null;
  const { record, stated } = data;
  if (record && record[1] >= RECORD_MIN_CONFIDENCE) return { value: record[0], confidence: record[1], kind: "record" };
  if (stated) return { value: stated[0], confidence: stated[1], kind: "stated" };
  if (record) return { value: record[0], confidence: record[1], kind: "record" };
  return null;
}

export function match(profile: Profile, candidate: Positions, bank: Bank): Match {
  const topics: Record<string, TopicMatch> = {};
  const used = { record: 0, stated: 0 };
  let weightedScore = 0, weightTotal = 0, covered = 0, possible = 0;

  for (const topic of bank.topics) {
    const axisIds = bank.axes.filter((axis) => axis.topic === topic.id && !profile.ignored.has(axis.id)).map((axis) => axis.id);
    let agreement = 0, weight = 0, have = 0;
    for (const axisId of axisIds) {
      const position = effectivePosition(candidate[axisId]);
      if (!position) continue;
      have += 1;
      const estimate = axisEstimate(profile, axisId);
      const w = position.confidence * estimate.certainty;
      if (w > 0) {
        agreement += w * (1 - Math.abs(estimate.mean - position.value) / 2);
        weight += w;
        used[position.kind] += 1;
      }
    }
    topics[topic.id] = { score: weight ? agreement / weight : null, coverage: axisIds.length ? have / axisIds.length : 0 };

    const importance = profile.importance[topic.id] ?? NORMAL;
    possible += importance * axisIds.length;
    covered += importance * have;
    if (weight) {
      weightedScore += importance * (agreement / weight);
      weightTotal += importance;
    }
  }

  const coverage = possible ? covered / possible : 0;
  const score = weightTotal && used.record + used.stated >= MIN_COMPARED ? weightedScore / weightTotal : null;
  return { score, coverage, limited: coverage < LIMITED_COVERAGE, topics, usedRecord: used.record, usedStated: used.stated };
}

// How much a race's candidates differ on each axis (0 = they agree).
export function candidateSpread(candidates: Positions[], bank: Bank): Record<string, number> {
  const spread: Record<string, number> = {};
  for (const axis of bank.axes) {
    const values = candidates.map((c) => effectivePosition(c[axis.id])).filter((p) => p !== null).map((p) => p.value);
    // With one candidate on file an answer still moves that match, so the axis is worth a little.
    if (values.length < 2) { spread[axis.id] = values.length ? ONE_SIDED : 0; continue; }
    const mean = values.reduce((a, b) => a + b, 0) / values.length;
    spread[axis.id] = Math.sqrt(values.reduce((a, b) => a + (b - mean) ** 2, 0) / values.length);
  }
  return spread;
}
