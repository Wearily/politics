"use client";

import Link from "../../components/Go";
import { preload } from "react-dom";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { IMPORTANT, axisEstimate, coreQuestions, nextQuestion, replay, withRaceIssues } from "../../lib/quiz";
import type { Answer, Bank, Question, RaceIssue } from "../../lib/quiz";
import { candidateSpread } from "../../lib/match";
import type { Positions } from "../../lib/match";
import { IssuePicker } from "../../components/IssuePicker";
import { pickedAxes } from "../../lib/picks";
import { fresh, load, save } from "../../lib/store";
import type { Saved } from "../../lib/store";
import { ProfileView } from "./profile";
import { at } from "../../lib/base";
import { TopBar } from "../../components/TopBar";
import { QuizWait } from "../../components/Wait";
import { WhereYouVote } from "../../components/WhereYouVote";
import { loadBallot, saveBallot } from "../../lib/ballot";

const DEEPER_TARGET = 25;      // the "about 25 more" the profile screen promises
const RACE_QUESTIONS = 6;      // a race quiz is short
const FOCUS_QUESTIONS = 12;    // the most asked in one go about the issues picked

// From the first statement shown to the second.
const STEPS: { label: string; dot: string }[] = [
  { label: "Much closer to the first", dot: "s2" },
  { label: "Somewhat closer to the first", dot: "s1" },
  { label: "In between", dot: "s0" },
  { label: "Somewhat closer to the second", dot: "s1" },
  { label: "Much closer to the second", dot: "s2" },
];
const VALUES: Answer[] = ["strong_a", "a", "between", "b", "strong_b"];

export default function QuizPage() {
  preload(at("/data/bank.json"), { as: "fetch", crossOrigin: "anonymous" });     // asked for with the page, not after its script
  const [bank, setBank] = useState<Bank | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [failed, setFailed] = useState(false);

  // A race quiz: /quiz?race=tx asks only about what separates that race's candidates.
  const [race, setRace] = useState<{ id: string; spread: Record<string, number>; start: number } | null>(null);

  useEffect(() => {
    const raceId = new URLSearchParams(window.location.search).get("race");
    fetch(at("/data/bank.json")).then((r) => r.json()).then(async (base: Bank) => {
      let loaded = base;
      const state = load(loaded.version);
      if (raceId && /^[a-z0-9-]+$/.test(raceId)) {
        try {
          const file: { candidates: { positions: Positions }[]; issues?: RaceIssue[] } = await fetch(at(`/data/race/${raceId}.json`)).then((r) => r.json());
          loaded = withRaceIssues(loaded, file.issues);
          setRace({ id: raceId, spread: candidateSpread(file.candidates.map((c) => c.positions ?? {}), loaded), start: state.answers.length });
          state.view = "quiz";
        } catch { /* unknown race: carry on with the base quiz */ }
      }
      setBank(loaded);
      setSaved(state);
    }).catch(() => setFailed(true));
  }, []);

  const update = useCallback((change: (old: Saved) => Saved) => {
    setSaved((old) => {
      if (!old) return old;
      const next = change(old);
      save(next);
      return next;
    });
  }, []);

  const importance = useMemo(
    () => Object.fromEntries((saved?.important ?? []).map((topic) => [topic, IMPORTANT])), [saved?.important]);
  const profile = useMemo(
    () => (bank && saved ? replay(bank, saved.answers, importance) : null), [bank, saved?.answers, importance]);

  if (failed) return <main className="page"><p>The questions could not be loaded. Check your connection and reload.</p></main>;
  if (!bank || !saved || !profile) return <QuizWait />;

  const core = coreQuestions(bank);
  const inCore = saved.answers.length < core.length;
  const raceAsked = race ? saved.answers.length - Math.max(race.start, core.length) : 0;
  const given = new Set(saved.answers.map(([id]) => id));

  // After the opening questions come a few about exactly what the person picked.
  const focusOn = saved.focus?.on ? bank.axes.filter((axis) => saved.focus!.on!.includes(axis.topic) || saved.focus!.on!.includes(axis.id))
    : pickedAxes(bank, saved.important);
  const focusMost = Math.min(FOCUS_QUESTIONS, 2 * focusOn.length);
  const focusAsked = saved.focus ? saved.answers.length - Math.max(saved.focus.from, core.length) : 0;
  const focused = saved.focus && !race && !inCore && focusAsked < focusMost
    ? nextQuestion(profile, bank, undefined, undefined, new Set(focusOn.map((axis) => axis.id))) : null;

  // Broad questions on the topics picked come first, while attention is fresh.
  const broad = [...core].sort((x, y) => Number(saved.important.includes(y.topic)) - Number(saved.important.includes(x.topic)));
  const question: Question | null = !saved.importanceDone ? null
    : inCore ? broad.find((item) => !given.has(item.id)) ?? null
    : focused ? focused
    : saved.view !== "quiz" ? null
    : race ? (raceAsked < RACE_QUESTIONS ? nextQuestion(profile, bank, 0.02, race.spread) : null)
    : nextQuestion(profile, bank);

  // In a race quiz, the race page is where you land once the questions run out.
  if (race && !inCore && saved.importanceDone && !question) {
    if (raceAsked > 0) {
      window.location.replace(at(`/race/${race.id}/`));
      return <main className="page" aria-busy="true" />;
    }
    // Nothing was asked: say so, instead of bouncing straight back to the race.
    return (
      <main className="page">
      <TopBar />
        <h1 className="h">Nothing more to ask for this race</h1>
        <p className="soft">You have already answered every question that separates these candidates, or too little is on file for them yet.</p>
        <div className="actions">
          <a className="primary" href={at(`/race/${race.id}/`)}>Back to the race</a>
          <a className="secondary" href={at("/quiz/")}>Go deeper on everything</a>
        </div>
      </main>
    );
  }

  const answer = (question: Question, value: Answer) =>
    update((old) => ({ ...old, answers: [...old.answers, [question.id, value]] }));
  const back = () => update((old) => ({ ...old, answers: old.answers.slice(0, -1), importanceDone: old.answers.length > 0,
    focus: old.focus && { ...old.focus, from: Math.min(old.focus.from, Math.max(0, old.answers.length - 1)) } }));

  if (question) {
    const deeper = saved.answers.length - core.length;
    return (
      <QuestionScreen
        key={question.id}
        question={question}
        topic={bank.topics.find((t) => t.id === question.topic)?.name ?? ""}
        flipped={flipFor(question.id, saved, update)}
        count={inCore ? `${saved.answers.length + 1} of ${core.length}`
          : focused ? `${focusAsked + 1} of up to ${focusMost}`
          : race ? `${raceAsked + 1} of up to ${RACE_QUESTIONS}` : `${deeper + 1} of about ${Math.max(DEEPER_TARGET, deeper + 1)}`}
        progress={inCore ? saved.answers.length / core.length : focused ? focusAsked / focusMost : race ? raceAsked / RACE_QUESTIONS : Math.min(1, deeper / DEEPER_TARGET)}
        onAnswer={(value) => answer(question, value)}
        note={focused && !saved.focus?.on ? "On what you picked" : undefined}
        onBack={back}
        onStop={inCore ? undefined : race ? () => { window.location.href = at(`/race/${race.id}/`); } : () => update((old) => ({ ...old, view: "profile", focus: null }))}
        stopLabel={race ? "Back to the race" : "See my results"}
      />
    );
  }

  if (!saved.importanceDone) {
    const picked = pickedAxes(bank, saved.important).length;
    return (
      <main className="page wide">
      <TopBar />
        <h1 className="h">What matters most to you?</h1>
        <p className="soft">Pick whole topics or single issues. You are asked about them, and they count for more in your matches.</p>
        <IssuePicker bank={bank} important={saved.important} onChange={(important) => update((old) => ({ ...old, important }))} />
        <div className="pickfoot">
          <button className="primary" onClick={() => {
            window.scrollTo(0, 0);
            update((old) => ({
              ...old, importanceDone: true, view: race ? "quiz" : "profile", focus: old.important.length ? { from: old.answers.length } : null,
              placing: old.placing ?? (!race && inCore && !loadBallot()),
            }));
          }}>
            {!picked ? (inCore ? "Skip" : "Done") : `Continue with ${picked} ${picked === 1 ? "issue" : "issues"}`}
          </button>
        </div>
      </main>
    );
  }

  if (saved.placing) {
    const placed = () => update((old) => ({ ...old, placing: false }));
    return (
      <main className="page">
        <TopBar />
        <h1 className="h">Find the races you vote in</h1>
        <p className="soft">Then you can see how each candidate on your ballot matches your answers.</p>
        <WhereYouVote action="Continue" done={(ballot) => { saveBallot(ballot); placed(); }} />
        <div className="actions"><button className="secondary" onClick={placed}>Skip and see my results</button></div>
        <div className="quizfoot"><button className="textlink" onClick={back}>Back</button></div>
      </main>
    );
  }

  const known = bank.axes.filter((axis) => axisEstimate(profile, axis.id).certainty > 0.05).length;
  return (
    <ProfileView
      bank={bank}
      profile={profile}
      important={saved.important}
      answers={saved.answers}
      known={known}
      more={nextQuestion(profile, bank) !== null}
      onDeeper={() => update((old) => ({ ...old, view: "quiz", focus: null }))}
      onAbout={(id) => { window.scrollTo(0, 0); update((old) => ({ ...old, focus: { from: old.answers.length, on: [id] } })); }}
      onPick={() => { window.scrollTo(0, 0); update((old) => ({ ...old, importanceDone: false })); }}
      onRestart={() => update((old) => fresh(old.bankVersion))}
    />
  );
}

// Which statement comes first is random per person and then fixed, so going
// back shows the same screen.
function flipFor(questionId: string, saved: Saved, update: (change: (old: Saved) => Saved) => void): boolean {
  if (questionId in saved.flips) return saved.flips[questionId];
  const flipped = Math.random() < 0.5;
  queueMicrotask(() => update((old) => (questionId in old.flips ? old : { ...old, flips: { ...old.flips, [questionId]: flipped } })));
  return flipped;
}

let asked = false;      // whether a question has been on screen since the page loaded

function QuestionScreen(props: {
  question: Question; topic: string; flipped: boolean; count: string; progress: number; note?: string;
  onAnswer: (value: Answer) => void; onBack?: () => void; onStop?: () => void; stopLabel?: string;
}) {
  const { question, flipped, onAnswer } = props;
  const [first] = useState(flipped);          // hold the order steady while this screen is up
  const values = first ? [...VALUES].reverse() : VALUES;

  // Each question is a new screen, so the button just pressed is gone. Move to
  // the new question, which a screen reader then reads out.
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (asked) top.current?.focus({ preventScroll: true });
    asked = true;
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const index = "12345".indexOf(event.key);
      if (index >= 0 && !event.metaKey && !event.ctrlKey && !event.altKey) onAnswer(values[index]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <main className="page">
      <TopBar />
      <div className="bar">
        <div className="track" role="progressbar" aria-label="Questions answered" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(props.progress * 100)}>
          <i style={{ width: `${props.progress * 100}%` }} />
        </div>
        <span className="count">{props.count}</span>
      </div>
      <h1 className="unseen">Quiz</h1>
      <div ref={top} className="question" role="group" aria-labelledby="ask first second" tabIndex={-1}>
      <p className="topic">{props.topic}{props.note && <span className="soft"> · {props.note}</span>}</p>
      <p className="prompt" id="ask">Which is closer to your view?</p>
      <p className="statement" id="first"><span className="unseen">First view: </span>{first ? question.b : question.a}</p>
      <ul className="scale">
        {STEPS.map((step, index) => (
          <li key={index}>
            <button onClick={() => onAnswer(values[index])}>
              <span className={`dot ${step.dot}`} aria-hidden="true" />
              {step.label}
            </button>
          </li>
        ))}
      </ul>
      <p className="statement" id="second"><span className="unseen">Second view: </span>{first ? question.a : question.b}</p>
      </div>
      <div className="quizfoot">
        <button className="textlink" onClick={props.onBack} disabled={!props.onBack}>Back</button>
        <span>
          <button className="textlink" onClick={() => onAnswer("neither")}>Neither</button>
          <button className="textlink" onClick={() => onAnswer("not_sure")}>Not sure</button>
          <button className="textlink" onClick={() => onAnswer("dont_care")}>Doesn’t matter to me</button>
        </span>
      </div>
      {props.onStop && <div className="actions"><button className="secondary" onClick={props.onStop}>{props.stopLabel}</button></div>}
    </main>
  );
}
