// What a person said matters to them. A pick is a whole topic or a single
// issue, by id; `important` holds both. Picking every issue of a topic is the
// same as picking the topic, and is stored that way.
import type { Axis, Bank } from "./quiz";

type Issues = Pick<Bank, "topics" | "axes" | "groups">;

export const isPicked = (important: string[], axis: Axis): boolean =>
  important.includes(axis.id) || important.includes(axis.topic);

export const pickedAxes = (bank: Issues, important: string[]): Axis[] => bank.axes.filter((axis) => isPicked(important, axis));

// Issues picked by themselves, not through their whole topic.
export const singles = (bank: Issues, important: string[]): Axis[] => bank.axes.filter((axis) => important.includes(axis.id));

// Topics with anything picked in them.
export const pickedTopics = (bank: Issues, important: string[]): string[] => [...new Set(pickedAxes(bank, important).map((axis) => axis.topic))];

// Turns issues on or off and tidies the list. Ids the bank does not know are dropped.
export function setPicked(bank: Issues, important: string[], axisIds: string[], on: boolean): string[] {
  const chosen = new Set(pickedAxes(bank, important).map((axis) => axis.id));
  for (const id of axisIds) if (on) chosen.add(id); else chosen.delete(id);
  return bank.topics.flatMap((topic) => {
    const all = bank.axes.filter((axis) => axis.topic === topic.id).map((axis) => axis.id);
    const mine = all.filter((id) => chosen.has(id));
    return mine.length && mine.length === all.length ? [topic.id] : mine;
  });
}

// Issues whose name, topic or other words contain every word typed.
export function findIssues(bank: Issues, typed: string): Axis[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const topics = new Map(bank.topics.map((topic) => [topic.id, topic.name]));
  return bank.axes.filter((axis) => {
    const text = [axis.name, topics.get(axis.topic), ...(axis.tags ?? [])].join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  });
}
