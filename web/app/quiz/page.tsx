"use client";

import Link from "../../components/Go";
import { preload } from "react-dom";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { IMPORTANT, axisEstimate, coreQuestions, nextQuestion, replay, withRaceIssues } from "../../lib/quiz";
import type { Answer, Bank, Question, RaceIssue } from "../../lib/quiz";
import { candidateSpread } from "../../lib/match";
import type { Positions } from "../../lib/match";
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
  const [placing, setPlacing] = useState(false);      // the last step, for anyone who has not said where they vote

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
  const question: Question | null = inCore ? core[saved.answers.length]
    : !saved.importanceDone || saved.view !== "quiz" ? null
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
  const back = () => update((old) => ({ ...old, answers: old.answers.slice(0, -1), importanceDone: old.answers.length > core.length && old.importanceDone }));

  if (question) {
    const deeper = saved.answers.length - core.length;
    return (
      <QuestionScreen
        key={question.id}
        question={question}
        topic={bank.topics.find((t) => t.id === question.topic)?.name ?? ""}
        flipped={flipFor(question.id, saved, update)}
        count={inCore ? `${saved.answers.length + 1} of ${core.length}`
          : race ? `${raceAsked + 1} of up to ${RACE_QUESTIONS}` : `${deeper + 1} of about ${Math.max(DEEPER_TARGET, deeper + 1)}`}
        progress={inCore ? saved.answers.length / core.length : race ? raceAsked / RACE_QUESTIONS : Math.min(1, deeper / DEEPER_TARGET)}
        onAnswer={(value) => answer(question, value)}
        onBack={saved.answers.length > 0 ? back : undefined}
        onStop={inCore ? undefined : race ? () => { window.location.href = at(`/race/${race.id}/`); } : () => update((old) => ({ ...old, view: "profile" }))}
        stopLabel={race ? "Back to the race" : "See my profile"}
      />
    );
  }

  if (!saved.importanceDone) {
    return (
      <main className="page">
      <TopBar />
        <h1 className="h">What matters most to you?</h1>
        <p className="soft">Pick any that do. They count for more when you are compared with candidates.</p>
        <div className="chips">
          {bank.topics.map((topic) => {
            const on = saved.important.includes(topic.id);
            return (
              <button key={topic.id} aria-pressed={on} onClick={() => update((old) => ({
                ...old, important: on ? old.important.filter((id) => id !== topic.id) : [...old.important, topic.id],
              }))}>{topic.name}</button>
            );
          })}
        </div>
        <button className="primary" onClick={() => {
          setPlacing(!race && !loadBallot());
          update((old) => ({ ...old, importanceDone: true, view: race ? "quiz" : "profile" }));
        }}>
          {saved.important.length || race ? "Continue" : "Skip"}
        </button>
        <div className="quizfoot"><button className="textlink" onClick={back}>Back</button></div>
      </main>
    );
  }

  if (placing) {
    return (
      <main className="page">
        <TopBar />
        <h1 className="h">Find the races you vote in</h1>
        <p className="soft">Then you can see how each candidate on your ballot matches your answers.</p>
        <WhereYouVote action="Continue" done={(ballot) => { saveBallot(ballot); setPlacing(false); }} />
        <div className="actions"><button className="secondary" onClick={() => setPlacing(false)}>Skip and see my results</button></div>
        <div className="quizfoot"><button className="textlink" onClick={() => { setPlacing(false); update((old) => ({ ...old, importanceDone: false })); }}>Back</button></div>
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
      onDeeper={() => update((old) => ({ ...old, view: "quiz" }))}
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
  question: Question; topic: string; flipped: boolean; count: string; progress: number;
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
      <p className="topic">{props.topic}</p>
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
