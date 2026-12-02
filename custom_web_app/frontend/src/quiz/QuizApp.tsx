import { useEffect, useRef, useState } from "react";
import { DECK_NOTES, QUESTIONS, SOURCES, TOPICS } from "./questions";
import type { Question, Topic } from "./questions";
import { exactScore, isWeak, loadSaved, makeSession, poolFor, questionSeed, shuffled, STORAGE_KEY } from "./engine";
import type { Answer, Confidence, Mode, Saved, Session } from "./engine";
import "./quiz.css";

const BANK = Object.fromEntries(QUESTIONS.map(q => [q.id, q]));
const pct = (n: number) => `${Math.round(n * 100)}%`;
const formatTime = (seconds: number) => `${Math.floor(Math.max(0, seconds) / 60)}:${String(Math.floor(Math.max(0, seconds) % 60)).padStart(2, "0")}`;
const MODES: { id: Mode; label: string; detail: string }[] = [
  { id: "practice", label: "Practice", detail: "Check each answer and read the code evidence." },
  { id: "exam", label: "Timed exam", detail: "90 seconds per question. Answers revealed at the end." },
  { id: "oral", label: "Oral defense", detail: "Explain aloud, then assess against a technical rubric." },
];
function readStore(): Saved {
  try { return loadSaved(localStorage.getItem(STORAGE_KEY)); } catch { return loadSaved(null); }
}
function Icon({ name }: { name: "arrow" | "check" | "flag" | "close" | "book" | "clock" }) {
  const paths = { arrow: "M5 12h14m-6-6 6 6-6 6", check: "m5 12 4 4L19 6", flag: "M5 21V4m0 0c5-4 9 4 14 0v10c-5 4-9-4-14 0", close: "m6 6 12 12M6 18 18 6", book: "M4 4h6c2 0 2 2 2 2s0-2 2-2h6v15h-6c-2 0-2 2-2 2s0-2-2-2H4zM12 6v15", clock: "M12 8v5l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0" };
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>;
}

function Sources({ question }: { question: Question }) {
  const [copied, setCopied] = useState("");
  return <details className="prep-sources"><summary><Icon name="book" /> Code & slide sources <span>{question.sources.length}</span></summary>
    {question.sources.map(key => {
      const s = SOURCES[key];
      return <div className="prep-source" key={key}><strong>{s.title}{key === "deck" && question.slide ? ` · Slide ${question.slide}` : ""}</strong>
        {s.path && <><code>{s.path}{s.line ? `:${s.line}` : ""}</code><button className="prep-text-button" onClick={async () => {
          try { await navigator.clipboard.writeText(`${s.path}${s.line ? `:${s.line}` : ""}`); setCopied(key); } catch { setCopied("failed"); }
        }}>{copied === key ? "Copied" : "Copy file location"}</button></>}
        {s.url && <a href={s.url} target="_blank" rel="noreferrer">Open reference ↗</a>}
        {s.note && <small>{s.note}</small>}
      </div>;
    })}
    {copied === "failed" && <p role="status">Copy unavailable here. Select the visible file path to copy it.</p>}
  </details>;
}

function Explanation({ question }: { question: Question }) {
  return <div className="prep-explanation"><h3>Why this answer holds</h3><p>{question.explanation}</p>
    {question.code && <pre><code>{question.code}</code></pre>}
    <div className="prep-trap"><strong>Watch for this</strong><p>{question.trap}</p></div>
    <div className="prep-followup"><strong>Expect a follow-up</strong><p>{question.followUp}</p></div>
    <Sources question={question} />
  </div>;
}

function QuestionCard({ question, session, stored, flagged, onFlag, onSubmit, onNext }: {
  question: Question; session: Session; stored?: Answer; flagged: boolean;
  onFlag: () => void; onSubmit: (answer: Answer) => void; onNext: () => void;
}) {
  const [selected, setSelected] = useState<number[]>(stored?.selected ?? []);
  const [confidence, setConfidence] = useState<Confidence>(stored?.confidence ?? "some");
  const [notes, setNotes] = useState(stored?.notes ?? "");
  const [revealed, setRevealed] = useState(Boolean(stored));
  const [rubric, setRubric] = useState<number[]>(stored?.rubric ?? []);
  const [elapsed, setElapsed] = useState(0);
  const started = useRef(Date.now());
  const notesRef = useRef<HTMLTextAreaElement>(null);
  const exam = session.mode === "exam";
  const graded = Boolean(stored) && !exam;
  const order = shuffled(question.options.map((_, i) => i), session.id ^ questionSeed(question.id));
  useEffect(() => { const id = window.setInterval(() => setElapsed(Math.floor((Date.now() - started.current) / 1000)), 1000); return () => clearInterval(id); }, []);
  const save = (score: number) => onSubmit({ selected, confidence, notes, rubric, score, seconds: elapsed });
  function toggle(index: number) {
    if (graded) return;
    setSelected(current => question.correct.length > 1 ? current.includes(index) ? current.filter(n => n !== index) : [...current, index] : [index]);
  }
  return <article className="prep-question">
    <div className="prep-question-meta"><span>{TOPICS[question.topic].label}</span><span>{question.kind === "oral" ? "Architecture defense" : question.correct.length > 1 ? "Select all that apply" : "Choose one answer"}</span><button aria-pressed={flagged} className={`prep-flag ${flagged ? "is-flagged" : ""}`} onClick={onFlag}><Icon name="flag" />{flagged ? "Flagged" : "Flag"}</button></div>
    <h2 tabIndex={-1}>{question.title}</h2><p className="prep-prompt">{question.prompt}</p>
    {question.kind === "choice" ? <fieldset className="prep-options"><legend className="prep-sr-only">{question.correct.length > 1 ? "Select all correct answers" : "Select one answer"}</legend>
      {order.map((index, position) => {
        const chosen = selected.includes(index);
        const correct = question.correct.includes(index);
        const style = graded ? correct ? "is-correct" : chosen ? "is-wrong" : "" : chosen ? "is-selected" : "";
        return <label className={`prep-option ${style}`} key={index}><input type={question.correct.length > 1 ? "checkbox" : "radio"} name={question.id} checked={chosen} onChange={() => toggle(index)} disabled={graded} /><span className="prep-letter">{String.fromCharCode(65 + position)}</span><span>{question.options[index]}</span>{graded && correct && <span className="prep-option-label">Correct</span>}{graded && chosen && !correct && <span className="prep-option-label">Your choice</span>}</label>;
      })}
    </fieldset> : <div className="prep-oral"><div className="prep-oral-instruction"><Icon name="clock" /><span>Speak your answer first. Aim for 60–90 seconds.</span><strong>{formatTime(elapsed)}</strong></div><label htmlFor={`notes-${question.id}`}>Your talking points <span>(optional, saved when assessed)</span></label><textarea ref={notesRef} id={`notes-${question.id}`} value={notes} onChange={e => setNotes(e.target.value)} disabled={graded} rows={4} placeholder="Evidence → judgment → policy → graph behavior → limitation" />
      {!revealed ? <button className="prep-button prep-button--secondary" onClick={() => setRevealed(true)}>Reveal answer rubric</button> : <div className="prep-rubric"><h3>Did your answer cover these points?</h3><p>Check only the points you actually explained. This is self-assessment.</p>{question.rubric.map((point, i) => <label key={point}><input type="checkbox" checked={rubric.includes(i)} disabled={graded} onChange={() => setRubric(current => current.includes(i) ? current.filter(n => n !== i) : [...current, i])} /><span>{point}</span></label>)}</div>}
    </div>}
    {!graded && (question.kind !== "oral" || revealed) && <fieldset className="prep-confidence"><legend>How certain are you?</legend>{([['unsure', 'Unsure'], ['some', 'Fairly sure'], ['confident', 'Confident']] as const).map(([value, label]) => <label className={confidence === value ? "is-active" : ""} key={value}><input type="radio" name={`confidence-${question.id}`} checked={confidence === value} onChange={() => setConfidence(value)} />{label}</label>)}</fieldset>}
    {graded && <div className={`prep-verdict ${stored?.score === 1 ? "prep-verdict--correct" : "prep-verdict--review"}`} role="status"><Icon name={stored?.score === 1 ? "check" : "book"} /><strong>{question.kind === "oral" ? `${rubric.length} of ${question.rubric.length} rubric points covered · self-assessed` : stored?.score === 1 ? "Correct" : "Review this decision"}</strong></div>}
    {(graded || question.kind === "oral" && revealed) && <Explanation question={question} />}
    <div className="prep-question-footer"><span>{exam ? "Exact-match scoring. Explanations appear after the exam." : question.kind === "oral" ? "No microphone or API required." : "Use the source to verify the reasoning."}</span>
      {graded ? <button className="prep-button" onClick={onNext}>{session.index === session.ids.length - 1 ? "View results" : "Next question"}<Icon name="arrow" /></button> : question.kind === "choice" ? <button className="prep-button" disabled={!selected.length} onClick={() => { save(exactScore(question, selected)); if (exam) onNext(); }}>{exam ? session.index === session.ids.length - 1 ? "Submit exam" : "Save & next" : "Check answer"}<Icon name="arrow" /></button> : revealed ? <button className="prep-button" onClick={() => save(rubric.length / question.rubric.length)}>Save self-assessment<Icon name="check" /></button> : null}
    </div>
  </article>;
}

export default function QuizApp() {
  const [saved, setSaved] = useState<Saved>(readStore);
  const [screen, setScreen] = useState<"home" | "session" | "results">("home");
  const [mode, setMode] = useState<Mode>("practice");
  const [topic, setTopic] = useState<Topic | "all">("all");
  const [length, setLength] = useState(12);
  const [search, setSearch] = useState("");
  const [reviewFilter, setReviewFilter] = useState("all");
  const [clock, setClock] = useState(Date.now());
  const [storageError, setStorageError] = useState(false);
  const [resetConfirm, setResetConfirm] = useState(false);
  const fileRef = useRef<HTMLAnchorElement>(null);
  const session = saved.session;
  const progress = saved.progress;
  const attempted = Object.keys(progress).filter(id => progress[id].attempts > 0).length;
  const weakCount = QUESTIONS.filter(q => isWeak(progress[q.id])).length;
  const mastered = QUESTIONS.filter(q => progress[q.id]?.attempts > 0 && progress[q.id].lastScore === 1 && progress[q.id].confidence === "confident").length;
  const readyPool = poolFor(mode, topic, progress);
  useEffect(() => { try { localStorage.setItem(STORAGE_KEY, JSON.stringify(saved)); setStorageError(false); } catch { setStorageError(true); } }, [saved]);
  useEffect(() => { const id = window.setInterval(() => setClock(Date.now()), 1000); return () => clearInterval(id); }, []);
  useEffect(() => {
    if (screen === "session" && session?.mode === "exam" && session.deadline && clock >= session.deadline && !session.finished) {
      setSaved(prev => ({ ...prev, session: prev.session ? { ...prev.session, finished: true } : null })); setScreen("results");
    }
  }, [clock, screen, session]);
  useEffect(() => { window.scrollTo({ top: 0, behavior: "instant" }); }, [screen, session?.index]);
  function start(weak = false, one?: Question) {
    const chosenMode = one ? one.kind === "oral" ? "oral" : "practice" : mode;
    const pool = one ? [one] : poolFor(chosenMode, topic, progress, weak);
    if (!pool.length) return;
    const seed = crypto.getRandomValues(new Uint32Array(1))[0];
    setSaved(prev => ({ ...prev, session: makeSession(pool, chosenMode, one ? 1 : length, seed) })); setScreen("session");
  }
  function flag(id: string) {
    setSaved(prev => {
      const old = prev.progress[id] ?? { attempts: 0, lastScore: 0, confidence: "some" as const, flagged: false };
      return { ...prev, progress: { ...prev.progress, [id]: { ...old, flagged: !old.flagged } } };
    });
  }
  function submit(answer: Answer) {
    setSaved(prev => {
      if (!prev.session) return prev;
      const id = prev.session.ids[prev.session.index];
      const old = prev.progress[id];
      const alreadyCounted = Boolean(prev.session.answers[id]);
      return { ...prev, session: { ...prev.session, answers: { ...prev.session.answers, [id]: answer } }, progress: { ...prev.progress, [id]: { attempts: (old?.attempts ?? 0) + (alreadyCounted ? 0 : 1), lastScore: answer.score, confidence: answer.confidence, flagged: old?.flagged ?? false } } };
    });
  }
  function next() {
    const last = session && session.index >= session.ids.length - 1;
    setSaved(prev => ({ ...prev, session: prev.session ? { ...prev.session, index: last ? prev.session.index : prev.session.index + 1, finished: Boolean(last) } : null }));
    if (last) setScreen("results");
  }
  function finish() { setSaved(prev => ({ ...prev, session: prev.session ? { ...prev.session, finished: true } : null })); setScreen("results"); }
  function exportResults() {
    const payload = { title: "Atenxion presentation rehearsal", exportedAt: new Date().toISOString(), sourceDeck: SOURCES.deck.path, adkVersion: "2.14.0", session, questions: session?.ids.map(id => ({ id, title: BANK[id].title, kind: BANK[id].kind, topic: BANK[id].topic, selfAssessed: BANK[id].kind === "oral", answer: session.answers[id] ?? null, selectedAnswers: session.answers[id]?.selected.map(i => BANK[id].options[i]) ?? [], expectedAnswers: BANK[id].correct.map(i => BANK[id].options[i]), expectedPoints: BANK[id].rubric, explanation: BANK[id].explanation, sources: BANK[id].sources.map(key => SOURCES[key]) })) };
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }));
    if (fileRef.current) { fileRef.current.href = url; fileRef.current.download = "atenxion-rehearsal-results.json"; fileRef.current.click(); }
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const selectedQuestion = session && BANK[session.ids[session.index]];
  const totalScore = session ? session.ids.reduce((sum, id) => sum + (session.answers[id]?.score ?? 0), 0) : 0;
  const answered = session ? Object.keys(session.answers).length : 0;
  const weakPool = poolFor(mode, topic, progress, true);
  const visibleResults = session?.ids.filter(id => reviewFilter === "all" || (session.answers[id]?.score ?? 0) < 1 || session.answers[id]?.confidence === "unsure") ?? [];
  const topicButtons = Object.entries(TOPICS) as [Topic, typeof TOPICS[Topic]][];
  return <div className="prep-app">
    <header className="prep-header"><a className="prep-brand" href="/explorer/quiz.html"><span className="prep-brand-mark">a</span><span>Atenxion<span>Research rehearsal</span></span></a><div className="prep-header-right"><span className="prep-version">ADK 2.14 · {QUESTIONS.length} questions</span><button className="prep-text-button" onClick={() => setScreen("home")}>Practice home</button></div></header>
    {storageError && <div className="prep-storage" role="alert">Browser storage is unavailable. This session still works, but progress will not survive a reload.</div>}
    {screen === "home" ? <div className="prep-home">
      <section className="prep-hero"><div><p className="prep-eyebrow">Presentation preparation</p><h1>Know your workflows.<br /><em>Defend your decisions.</em></h1><p className="prep-hero-description">Hard questions from your actual code and presentation. Trace the graph, challenge the claims, and rehearse the questions your team will ask.</p><div className="prep-hero-facts"><span>48 technical questions</span><span>16 oral defenses</span><span>8 topics</span></div></div><div className="prep-progress-overview"><span>Your preparation</span><strong>{attempted}<small> / {QUESTIONS.length}</small></strong><p>questions attempted</p><div className="prep-bar"><span style={{ width: pct(attempted / QUESTIONS.length) }} /></div><div className="prep-mini-stats"><div><strong>{mastered}</strong><span>Correct & confident*</span></div><div><strong>{weakCount}</strong><span>To revisit</span></div></div><small>*Oral answers use your self-assessment.</small></div></section>
      {session && <div className="prep-resume"><div><strong>{session.finished ? "Your last session is ready to review." : `You have an unfinished ${session.mode === "exam" ? "exam" : "session"}.`}</strong><span>{Object.keys(session.answers).length} of {session.ids.length} answered{session.deadline && !session.finished ? ` · ${formatTime((session.deadline - clock) / 1000)} remaining` : " · Progress saved in this browser"}</span></div><button className="prep-button prep-button--secondary" onClick={() => setScreen(session.finished ? "results" : "session")}>{session.finished ? "Review results" : "Resume"}<Icon name="arrow" /></button></div>}
      <div className="prep-home-columns"><section className="prep-setup"><div className="prep-section-heading"><span className="prep-section-number">01</span><h2>Set up your rehearsal</h2></div><div className="prep-mode-grid">{MODES.map(m => <button key={m.id} className={`prep-mode ${mode === m.id ? "is-active" : ""}`} aria-pressed={mode === m.id} onClick={() => setMode(m.id)}><strong>{m.label}</strong><span>{m.detail}</span>{mode === m.id && <Icon name="check" />}</button>)}</div>
        <div className="prep-config"><label>Topic<select value={topic} onChange={e => setTopic(e.target.value as Topic | "all")}><option value="all">All eight topics</option>{topicButtons.map(([key, t]) => <option key={key} value={key}>{t.label}</option>)}</select></label><label>Session length<select value={length} onChange={e => setLength(Number(e.target.value))}><option value={12}>12 questions</option><option value={24}>24 questions</option><option value={0}>All available</option></select></label></div>
        <div className="prep-launch"><button className="prep-button" disabled={!readyPool.length} onClick={() => start()}>{mode === "exam" ? "Start timed exam" : mode === "oral" ? "Start oral defense" : "Start practice"}<Icon name="arrow" /></button><span>{Math.min(length || readyPool.length, readyPool.length)} questions{mode === "exam" ? ` · ${Math.min(length || readyPool.length, readyPool.length) * 1.5} minutes` : " · Untimed"}</span></div><button className="prep-text-button prep-review-button" disabled={!weakPool.length} onClick={() => start(true)}>Review weak or flagged questions ({weakPool.length} in this selection)</button>
        <p className="prep-local-note">Runs entirely in your browser. No API keys, model calls, or microphone access. Progress stays on this browser and origin.</p>
      </section><aside className="prep-slide-notes"><p className="prep-eyebrow">Before you present</p><h2>Three slide claims to prepare for</h2><p>The quiz checks your slides against the current code. These are real differences in the inspected deck.</p>{DECK_NOTES.map(n => <div className="prep-deck-note" key={n.slide}><span>Slide {n.slide}</span><strong>{n.title}</strong><p>{n.detail}</p></div>)}<small>Source: Decisions API Presentation (1).pptx · 26 slides. Checked November 16, 2026. The deck itself has not been edited.</small></aside></div>
      <section className="prep-topic-section"><div className="prep-section-heading"><span className="prep-section-number">02</span><h2>Choose your weak spot</h2></div><div className="prep-topic-grid">{topicButtons.map(([key, t], index) => {
        const qs = QUESTIONS.filter(q => q.topic === key); const done = qs.filter(q => progress[q.id]?.attempts > 0).length;
        return <button className={`prep-topic ${topic === key ? "is-active" : ""}`} key={key} onClick={() => { setTopic(key); document.querySelector(".prep-setup")?.scrollIntoView({ behavior: "smooth", block: "start" }); }}><span className="prep-topic-index">{String(index + 1).padStart(2, "0")}</span><strong>{t.label}</strong><p>{t.description}</p><div className="prep-bar"><span style={{ width: pct(done / qs.length) }} /></div><small>{done} / {qs.length} attempted</small></button>;
      })}</div></section>
      <details className="prep-bank"><summary>Browse the question bank <span>{QUESTIONS.length} questions</span></summary><label className="prep-sr-only" htmlFor="prep-search">Search questions</label><input id="prep-search" placeholder="Search: answer_key, invoice, retry, slide…" value={search} onChange={e => setSearch(e.target.value)} /><div className="prep-bank-list">{QUESTIONS.filter(q => `${q.title} ${q.prompt} ${TOPICS[q.topic].label}`.toLowerCase().includes(search.toLowerCase())).map(q => <button key={q.id} onClick={() => start(false, q)}><span>{TOPICS[q.topic].label}{q.slide ? ` · Slide ${q.slide}` : ""}</span><strong>{q.title}</strong><small>{q.kind === "oral" ? "Oral defense" : "Technical question"}</small><Icon name="arrow" /></button>)}</div></details>
      <footer className="prep-home-footer"><p>Questions reflect the inspected research implementation. Architecture proposals and existing behavior are identified separately.</p>{resetConfirm ? <div><span>Clear saved progress and the current session?</span><button className="prep-text-button" onClick={() => { setSaved({ version: 1, progress: {}, session: null }); setResetConfirm(false); }}>Yes, clear</button><button className="prep-text-button" onClick={() => setResetConfirm(false)}>Cancel</button></div> : <button className="prep-text-button" onClick={() => setResetConfirm(true)}>Reset saved progress</button>}</footer>
    </div> : session && screen === "session" && selectedQuestion ? <div className="prep-workspace"><aside className="prep-session-sidebar"><p className="prep-eyebrow">{session.mode === "exam" ? "Timed exam" : session.mode === "oral" ? "Oral defense" : "Practice session"}</p><h1>Make your case.</h1><p>Question {session.index + 1} of {session.ids.length}</p><div className="prep-bar"><span style={{ width: pct(answered / session.ids.length) }} /></div>{session.mode === "exam" && session.deadline && <div className={`prep-timer ${session.deadline - clock < 60_000 ? "is-urgent" : ""}`}><Icon name="clock" /><strong>{formatTime((session.deadline - clock) / 1000)}</strong><span>remaining</span></div>}<div className="prep-question-map" aria-label="Question navigation">{session.ids.map((id, i) => <button key={id} className={`${i === session.index ? "is-current" : ""} ${session.answers[id] ? "is-answered" : ""}`} aria-label={`Question ${i + 1}${session.answers[id] ? ", answered" : ""}`} aria-current={i === session.index ? "step" : undefined} onClick={() => setSaved(prev => ({ ...prev, session: prev.session ? { ...prev.session, index: i } : null }))}>{i + 1}</button>)}</div><p className="prep-sidebar-note">{session.mode === "exam" ? "Answers remain hidden until you finish. Unanswered questions score zero." : "Use the numbered buttons to revisit a question. Flag anything you want to rehearse again."}</p><button className="prep-text-button" onClick={() => setScreen("home")}>Save & leave</button><button className="prep-text-button" onClick={finish}>Finish session</button></aside>
      <QuestionCard key={`${session.id}-${selectedQuestion.id}`} question={selectedQuestion} session={session} stored={session.answers[selectedQuestion.id]} flagged={Boolean(progress[selectedQuestion.id]?.flagged)} onFlag={() => flag(selectedQuestion.id)} onSubmit={submit} onNext={next} />
    </div> : session && screen === "results" ? <div className="prep-results"><p className="prep-eyebrow">Session review</p><div className="prep-result-heading"><div><h1>{session.mode === "oral" ? "How well did you explain it?" : "What needs another look?"}</h1><p>{answered} of {session.ids.length} answered · {session.mode === "oral" ? "Rubric coverage is self-assessed, not an automatic accuracy grade." : "Exact-match scoring. Unanswered questions count as incorrect."}</p></div><div className="prep-result-score"><strong>{pct(totalScore / session.ids.length)}</strong><span>{session.mode === "oral" ? "rubric coverage" : `${totalScore} / ${session.ids.length} correct`}</span></div></div>
      <div className="prep-result-actions"><button className="prep-button" onClick={() => { setMode(session.mode); setScreen("home"); }}>Choose another session<Icon name="arrow" /></button><button className="prep-button prep-button--secondary" onClick={() => {
        const weak = session.ids.filter(id => (session.answers[id]?.score ?? 0) < 1 || session.answers[id]?.confidence === "unsure" || progress[id]?.flagged).map(id => BANK[id]);
        if (!weak.length) return;
        setSaved(prev => ({ ...prev, session: makeSession(weak, session.mode === "exam" ? "practice" : session.mode, 0, crypto.getRandomValues(new Uint32Array(1))[0]) })); setScreen("session");
      }} disabled={!session.ids.some(id => (session.answers[id]?.score ?? 0) < 1 || session.answers[id]?.confidence === "unsure" || progress[id]?.flagged)}>Retry weak questions</button><button className="prep-text-button" onClick={exportResults}>Export results JSON</button><a ref={fileRef} hidden>Download results</a></div>
      <div className="prep-result-topics">{topicButtons.filter(([key]) => session.ids.some(id => BANK[id].topic === key)).map(([key, t]) => { const qs = session.ids.filter(id => BANK[id].topic === key); return <div key={key}><span>{t.label}</span><strong>{pct(qs.reduce((sum, id) => sum + (session.answers[id]?.score ?? 0), 0) / qs.length)}</strong></div>; })}</div>
      <div className="prep-review-heading"><h2>Answer review</h2><label>Show<select value={reviewFilter} onChange={e => setReviewFilter(e.target.value)}><option value="all">All questions</option><option value="weak">Incorrect, partial or unsure</option></select></label></div>
      {visibleResults.length ? visibleResults.map(id => { const q = BANK[id]; const a = session.answers[id]; return <details className="prep-result-item" key={id}><summary><span className={`prep-result-status ${a?.score === 1 ? "is-correct" : ""}`}>{!a ? "Unanswered" : q.kind === "oral" ? `${Math.round(a.score * 100)}% rubric` : a.score === 1 ? "Correct" : "Review"}</span><span><small>{TOPICS[q.topic].label}</small><strong>{q.title}</strong></span><span className="prep-result-confidence">{a?.confidence === "confident" && a.score < 1 ? "Confident miss" : a?.confidence === "unsure" ? "Unsure" : ""}</span></summary><p className="prep-prompt">{q.prompt}</p>{q.kind === "choice" ? <><h3>Your answer</h3><p>{a?.selected.map(i => q.options[i]).join("\n") || "No answer submitted."}</p><h3>Expected answer</h3><ul>{q.correct.map(i => <li key={i}>{q.options[i]}</li>)}</ul></> : <><h3>Answer rubric</h3><ul>{q.rubric.map(r => <li key={r}>{r}</li>)}</ul>{a?.notes && <><h3>Your notes</h3><p className="prep-saved-notes">{a.notes}</p></>}</>}<Explanation question={q} /><button className="prep-text-button" onClick={() => flag(id)}>{progress[id]?.flagged ? "Remove flag" : "Flag for another rehearsal"}</button></details>; }) : <p>No incorrect, partial or unsure answers in this session.</p>}
    </div> : null}
  </div>;
}
