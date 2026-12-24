import type { Metadata } from "next";
import Link from "../../components/Go";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { SectionNav } from "../../components/SectionNav";
import { TopBar } from "../../components/TopBar";
import { TryMatch } from "../../components/TryMatch";
import { legislatures } from "../../lib/data";
import { LIMITED_COVERAGE, MIN_COMPARED } from "../../lib/match";
import type { Positions } from "../../lib/match";
import { ACTIONS, DEBATE_WEIGHT, NO_REACH, PARTY_BREAK, RECORD_HALVES, STATED_HALVES } from "../../lib/method";
import { IMPORTANT, coreQuestions } from "../../lib/quiz";
import type { Bank } from "../../lib/quiz";

export const metadata: Metadata = {
  title: "How this works · Politics",
  description: "Where candidates’ positions and match scores come from, and what is still missing.",
};

const EXAMPLE = "health_drug_prices";
const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
const PARTS = [
  { id: "you", label: "Your side" }, { id: "them", label: "Their side" }, { id: "match", label: "The match" },
  { id: "limits", label: "What’s missing" }, { id: "sources", label: "Sources" }, { id: "privacy", label: "Privacy" },
];
const OFFICES: [string, string][] = [
  ["us_president", "President"], ["us_senate", "U.S. Senate"], ["us_house", "U.S. House"], ["governor", "Governor"],
  ["state_senate", "State senates"], ["state_house", "State houses"],
];
const FACTS: [string, string][] = [["photo", "Photo"], ["age", "Age"], ["website", "Website"], ["positions", "Positions"]];
type OnFile = {
  sources: { id: string; what: string; name: string; url: string; checked: string | null }[];
  coverage: Record<string, Record<string, number>>;
};
const day = (date: string) => new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

type Field = { candidates: { id: number; positions?: Positions }[] };
const data = <T,>(file: string) => JSON.parse(readFileSync(path.join(process.cwd(), "public", "data", file), "utf8")) as T;

export default function HowPage() {
  const bank = data<Bank>("bank.json");
  const placed = { record: new Set<number>(), stated: new Set<number>() };
  for (const file of readdirSync(path.join(process.cwd(), "public", "data", "race"))) {
    for (const person of data<Field>(`race/${file}`).candidates) {
      for (const axis of Object.values(person.positions ?? {})) {
        if (axis.record) placed.record.add(person.id);
        if (axis.stated) placed.stated.add(person.id);
      }
    }
  }
  const states = legislatures();
  const { sources, coverage } = data<OnFile>("sources.json");
  const core = coreQuestions(bank).length;
  const heaviest = Math.max(...ACTIONS.map((action) => action.weight));
  return (
    <main className="page wide how">
      <TopBar />
      <h1 className="h">How this works</h1>
      <p className="summary">You and the candidates are placed on the same {bank.axes.length} issues. The match is how close you sit.</p>
      <SectionNav items={PARTS} />

      <section id="you">
        <h2 className="sub">Your side</h2>
        <ul className="howlist">
          <li><b>{core} questions to start,</b> one for each topic. Each gives two views, in random order, and asks which is closer to yours.</li>
          <li><b>Then the ones that tell us most.</b> Each next question goes where your view is least clear, or, for one race, where its candidates differ.</li>
          <li><b>You set the weight.</b> Topics you pick count {WORDS[IMPORTANT]} times. “Doesn’t matter to me” leaves an issue out.</li>
        </ul>
      </section>

      <section id="them">
        <h2 className="sub">Their side</h2>
        <div className="howsplit">
          <div>
            <h3 className="listhead">How much each act counts</h3>
            <ul className="weights">
              {ACTIONS.map((action) => (
                <li key={action.key}>
                  <span>{action.label}</span>
                  <span className="bar2"><i style={{ width: `${(action.weight / heaviest) * 100}%` }} /></span>
                  <span className="num">{action.weight.toFixed(1)}</span>
                </li>
              ))}
            </ul>
            <p className="soft small">Voting against their own party counts {PARTY_BREAK} times as much. A vote to end debate counts {DEBATE_WEIGHT === 0.5 ? "half" : DEBATE_WEIGHT}.</p>
          </div>
          <ul className="howlist">
            <li><b>What they did comes first.</b> What they say is used where the record is thin. When the two are far apart, their page says so.</li>
            <li><b>A no is not the opposite of a yes.</b> People vote no for many reasons, so it moves them only {NO_REACH === 0.5 ? "half as far" : `${NO_REACH} as far`}.</li>
            <li><b>A governor’s veto counts as a no.</b> A signature counts for less than a yes vote, since governors sign most of what reaches them.</li>
            <li><b>Mixed packages don’t count.</b> When one vote covers unrelated things, we show it but take no position from it.</li>
            <li><b>Bills change on the way.</b> When parts were added after the summary was written, we say which, and a no on that vote moves nobody. Congress also reuses bill numbers, so a vote is judged by what the bill was that day.</li>
            <li><b>The reasons are their own.</b> For the most contested votes we list what each side argued, in the words of members who spoke in the debate.</li>
            <li><b>Newer counts more.</b> A vote loses half its weight every {WORDS[RECORD_HALVES]} years, a statement every {WORDS[STATED_HALVES]}.</li>
            <li><b>AI reads speeches without knowing who spoke.</b> Two readings must agree, and the quote must be word for word in the Congressional Record.</li>
            <li><b>AI reads the bills, twice.</b> It sees the title and official summary, or only the title for state bills, and not who voted for it. The second time the ends of each scale are swapped, and a reading is used only if both agree.</li>
          </ul>
        </div>
      </section>

      <section id="match">
        <h2 className="sub">The match</h2>
        <div className="howsplit">
          <TryMatch axis={bank.axes.find((axis) => axis.id === EXAMPLE)!} />
          <ul className="howlist">
            <li><b>Same spot is 100%, opposite ends is 0%.</b> Issues are averaged into topics, and topics into one number.</li>
            <li><b>What you pick counts more.</b> A topic or issue you picked weighs three times as much as one you did not.</li>
            <li><b>Firm evidence counts more.</b> An issue weighs less when your answers or their record say little about it.</li>
            <li><b>Too little to go on, no number.</b> We need at least {WORDS[MIN_COMPARED]} issues in common. If they have a position on less than {LIMITED_COVERAGE === 0.5 ? "half" : `${LIMITED_COVERAGE * 100}%`} of the issues you answered on, the match is marked “limited.”</li>
            <li><b>Your match ignores party.</b> Party is used in one place only: a vote against their own side counts for more.</li>
          </ul>
        </div>
      </section>

      <section id="limits">
        <h2 className="sub">What’s missing</h2>
        <p className="howlead">This is a trial run. No person has checked the positions yet, and some will be wrong.</p>
        <div className="stats">
          <div><b>{placed.record.size}</b><span>candidates placed by votes and bills, in Congress, a legislature or as governor</span></div>
          <div><b>{placed.stated.size}</b><span>candidates placed by what they say</span></div>
          <div><b>{states.filter((state) => state.roll_calls > 0).length} of {states.length}</b><span>state legislatures with votes loaded</span></div>
        </div>
        <ul className="howlist">
          <li><b>Most challengers have no match score.</b> Someone who has never held office has no votes for us to read, and few campaign sites have been read.</li>
          <li><b>Statements have three sources.</b> What members of Congress said on the floor, a few campaign sites, and Wikipedia. The last is labeled “Reported position” and counts for less.</li>
          <li><b>State records are partly read.</b> Only the most contested state bills count toward positions so far, and we judged those by their titles.</li>
        </ul>
        <div className="onfile">
          <table>
            <caption>Candidates on this site, and what we have on them</caption>
            <thead><tr><th scope="col">Office</th><th scope="col">People</th>{FACTS.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}</tr></thead>
            <tbody>
              {OFFICES.filter(([office]) => coverage[office]?.people).map(([office, label]) => (
                <tr key={office}>
                  <th scope="row">{label}</th>
                  <td>{coverage[office].people.toLocaleString("en-US")}</td>
                  {FACTS.map(([key]) => <td key={key}>{Math.round((coverage[office][key] / coverage[office].people) * 100)}%</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>See a mistake? <a href="https://github.com/Wearily/politics/issues">Report it</a> (needs a free GitHub account). The <a href="https://github.com/Wearily/politics">code and every reading</a> are public.</p>
      </section>

      <section id="sources">
        <h2 className="sub">Sources</h2>
        <ul className="plain howsources">
          {sources.map((source) => (
            <li key={source.id}>
              <span>{source.what}</span>
              <span>{source.url ? <a href={source.url}>{source.name}</a> : source.name}
                {source.checked && <small className="soft">Checked {day(source.checked)}</small>}</span>
            </li>
          ))}
        </ul>
        <p className="soft small">This site never calls a race. Any projection shown names the outlet that made it.</p>
      </section>

      <section id="privacy">
        <h2 className="sub">Privacy</h2>
        <ul className="howlist">
          <li><b>Your answers stay in your browser.</b> There is no account, and we never receive them.</li>
          <li><b>A street address goes to the Census Bureau</b> to find your district. We don’t see or keep it. A ZIP code or city is looked up on your device.</li>
          <li><b>Other sites can see your visit.</b> GitHub hosts these pages and Wikimedia serves many of the photos, so both can see your IP address.</li>
        </ul>
      </section>
      <div className="actions"><Link className="primary" href="/quiz">Take the quiz</Link></div>
    </main>
  );
}
