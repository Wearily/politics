import type { Answer, Bank } from "./quiz";

// What a person said on each topic, in the words of the statement they
// picked: nothing here is estimated, so it can be shown and shared as theirs.

export type Side = "much" | "somewhat" | "between" | "neither" | "not_sure" | "dont_care";
export type TopicView = { id: string; name: string; side: Side; text: string | null; both: [string, string] };

const SIDES: Record<Answer, Side> = {
  strong_a: "much", a: "somewhat", between: "between", b: "somewhat", strong_b: "much",
  neither: "neither", not_sure: "not_sure", dont_care: "dont_care",
};

export function topicViews(bank: Bank, answers: [string, Answer][]): TopicView[] {
  const given = new Map(answers);
  return bank.questions.filter((question) => question.core && given.has(question.id)).map((question) => {
    const answer = given.get(question.id)!;
    return {
      id: question.topic, name: bank.topics.find((topic) => topic.id === question.topic)?.name ?? "", side: SIDES[answer],
      text: answer === "a" || answer === "strong_a" ? question.a : answer === "b" || answer === "strong_b" ? question.b : null,
      both: [question.a, question.b],
    };
  });
}

// Topics that matter most to the person first, the rest in the bank's order.
export const byImportance = <T extends { id: string }>(topics: T[], important: string[]): T[] =>
  [...topics].sort((x, y) => Number(important.includes(y.id)) - Number(important.includes(x.id)));

export const MOST_SHARED = 6;      // what fits on the picture at a readable size

// Only topics where a statement was picked can be shared; the rest have no words of their own.
export const shareable = (views: TopicView[]) => views.filter((view) => view.text !== null);

// The topics a summary starts with: what matters most, then what was answered most firmly.
export function firstPicks(views: TopicView[], important: string[]): string[] {
  const rank = (view: TopicView) => (important.includes(view.id) ? 0 : 2) + (view.side === "much" ? 0 : 1);
  return [...shareable(views)].sort((x, y) => rank(x) - rank(y)).slice(0, MOST_SHARED).map((view) => view.id);
}

export function shareText(views: TopicView[], url: string): string {
  return ["Where I stand", "", ...views.map((view) => `${view.name}: ${view.text}`), "", `Where do you stand? ${url}`].join("\n");
}

// Breaks text into lines no wider than `width`, as `measure` sees them.
export function wrap(text: string, width: number, measure: (line: string) => number): string[] {
  const rows: string[] = [];
  let row = "";
  for (const word of text.split(" ")) {
    const longer = row ? `${row} ${word}` : word;
    if (row && measure(longer) > width) { rows.push(row); row = word; } else row = longer;
  }
  return row ? [...rows, row] : rows;
}
