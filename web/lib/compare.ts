// Lines up a few people issue by issue. Pure, so it can be tested without a browser.
import { effectivePosition } from "./match.ts";
import type { AxisPosition, Positions } from "./match.ts";
import type { Axis } from "./quiz.ts";

export type Line = { axis: Axis; at: (AxisPosition | null)[]; spread: number | null };
export const MOST = 3;             // people side by side
export const APART = 0.75;         // on the −1..+1 scale: more than one step of the five-step wording

// Issues where at least one person has a position; spread is how far apart the
// outermost two are, or null when fewer than two have one.
export function lines(people: Positions[], axes: Axis[]): Line[] {
  return axes.flatMap((axis) => {
    const at = people.map((positions) => effectivePosition(positions[axis.id]));
    const values = at.filter((position) => position !== null).map((position) => position.value);
    if (!values.length) return [];
    return [{ axis, at, spread: values.length > 1 ? Math.max(...values) - Math.min(...values) : null }];
  });
}
export const differ = (line: Line) => line.spread !== null && line.spread >= APART;

// Who to start with: the ones asked for, otherwise the first with positions on file.
export function pick(asked: number[], people: { id: number; positions?: Positions }[]): number[] {
  const known = people.filter((person) => Object.keys(person.positions ?? {}).length > 0).map((person) => person.id);
  const chosen = asked.filter((id) => known.includes(id)).slice(0, MOST);
  return chosen.length > 1 ? chosen : [...chosen, ...known.filter((id) => !chosen.includes(id))].slice(0, 2);
}
