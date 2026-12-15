"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { IMPORTANT, axisEstimate, coreQuestions, nextQuestion, replay } from "../../lib/quiz";
import type { Answer, Bank, Question } from "../../lib/quiz";
import { ProfileView } from "./profile";

const STORE = "poltics.quiz.v1";
const DEEPER_TARGET = 25;      // the "about 25 more" the profile screen promises

type Saved = {
  bankVersion: number;
  answers: [string, Answer][];
  important: string[];
  importanceDone: boolean;
  flips: Record<string, boolean>;   // question id -> statement B shown first
  view: "quiz" | "profile";
};

const fresh = (bankVersion: number): Saved =>
  ({ bankVersion, answers: [], important: [], importanceDone: false, flips: {}, view: "quiz" });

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
  const [bank, setBank] = useState<Bank | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetch("/data/bank.json").then((r) => r.json()).then((loaded: Bank) => {
      let state = fresh(loaded.version);
      try {
        const stored = JSON.parse(localStorage.getItem(STORE) ?? "null") as Saved | null;
        if (stored && stored.bankVersion === loaded.version) state = stored;
      } catch { /* unreadable storage: start over */ }
      setBank(loaded);
      setSaved(state);
    }).catch(() => setFailed(true));
  }, []);

  const update = useCallback((change: (old: Saved) => Saved) => {
    setSaved((old) => {
      if (!old) return old;
      const next = change(old);
      try { localStorage.setItem(STORE, JSON.stringify(next)); } catch { /* private mode */ }
      return next;
    });
  }, []);

  const importance = useMemo(
    () => Object.fromEntries((saved?.important ?? []).map((topic) => [topic, IMPORTANT])), [saved?.important]);
  const profile = useMemo(
    () => (bank && saved ? replay(bank, saved.answers, importance) : null), [bank, saved?.answers, importance]);

  if (failed) return <main className="page"><p>The questions could not be loaded. Check your connection and reload.</p></main>;
  if (!bank || !saved || !profile) return <main className="page" aria-busy="true" />;

  const core = coreQuestions(bank);
  const inCore = saved.answers.length < core.length;
  const question: Question | null = inCore ? core[saved.answers.length]
    : saved.importanceDone && saved.view === "quiz" ? nextQuestion(profile, bank) : null;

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
        count={inCore ? `${saved.answers.length + 1} of ${core.length}` : `${deeper + 1} of about ${Math.max(DEEPER_TARGET, deeper + 1)}`}
        progress={inCore ? saved.answers.length / core.length : Math.min(1, deeper / DEEPER_TARGET)}
        onAnswer={(value) => answer(question, value)}
        onBack={saved.answers.length > 0 ? back : undefined}
        onStop={inCore ? undefined : () => update((old) => ({ ...old, view: "profile" }))}
      />
    );
  }

  if (!saved.importanceDone) {
    return (
      <main className="page">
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
        <button className="primary" onClick={() => update((old) => ({ ...old, importanceDone: true, view: "profile" }))}>
          {saved.important.length ? "See my profile" : "Skip and see my profile"}
        </button>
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
      answered={saved.answers.length}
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

function QuestionScreen(props: {
  question: Question; topic: string; flipped: boolean; count: string; progress: number;
  onAnswer: (value: Answer) => void; onBack?: () => void; onStop?: () => void;
}) {
  const { question, flipped, onAnswer } = props;
  const [first] = useState(flipped);          // hold the order steady while this screen is up
  const values = first ? [...VALUES].reverse() : VALUES;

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
      <div className="bar">
        <div className="track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(props.progress * 100)}>
          <i style={{ width: `${props.progress * 100}%` }} />
        </div>
        <span className="count">{props.count}</span>
      </div>
      <p className="topic">{props.topic}</p>
      <p className="prompt">Which is closer to your view?</p>
      <p className="statement">{first ? question.b : question.a}</p>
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
      <p className="statement">{first ? question.a : question.b}</p>
      <div className="quizfoot">
        <button className="textlink" onClick={props.onBack} disabled={!props.onBack}>Back</button>
        <span>
          <button className="textlink" onClick={() => onAnswer("not_sure")}>Not sure</button>
          <button className="textlink" onClick={() => onAnswer("dont_care")}>Doesn’t matter to me</button>
        </span>
      </div>
      {props.onStop && <div className="actions"><button className="secondary" onClick={props.onStop}>See my profile</button></div>}
    </main>
  );
}
