import { QUESTIONS } from "./questions";
import type { Question, Topic } from "./questions";

export type Mode = "practice" | "exam" | "oral";
export type Confidence = "unsure" | "some" | "confident";
export type Answer = { selected: number[]; score: number; confidence: Confidence; rubric: number[]; notes: string; seconds: number };
export type Session = { id: number; mode: Mode; ids: string[]; index: number; answers: Record<string, Answer>; startedAt: number; deadline: number | null; finished: boolean };
export type Progress = Record<string, { attempts: number; lastScore: number; confidence: Confidence; flagged: boolean }>;
export type Saved = { version: 1; progress: Progress; session: Session | null };
export const STORAGE_KEY = "atenxion-presentation-rehearsal-v1";
const ids = new Set(QUESTIONS.map(q => q.id));

export function shuffled<T>(values: readonly T[], seed: number): T[] {
  const result = [...values];
  let state = seed >>> 0;
  function random() {
    state += 0x6D2B79F5;
    let t = Math.imul(state ^ state >>> 15, 1 | state);
    t ^= t + Math.imul(t ^ t >>> 7, 61 | t);
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  }
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}
export function exactScore(question: Question, selected: number[]): number {
  return selected.length === question.correct.length && new Set(selected).size === selected.length && question.correct.every(i => selected.includes(i)) ? 1 : 0;
}
export function questionSeed(id: string): number {
  return [...id].reduce((n, c) => Math.imul(n, 31) + c.charCodeAt(0), 17) >>> 0;
}
export function poolFor(mode: Mode, topic: Topic | "all", progress: Progress, weak = false): Question[] {
  return QUESTIONS.filter(q => (mode === "oral" ? q.kind === "oral" : q.kind === "choice") &&
    (topic === "all" || q.topic === topic) && (!weak || isWeak(progress[q.id])));
}
export function isWeak(item: Progress[string] | undefined): boolean {
  return Boolean(item && (item.flagged || item.attempts > 0 && (item.lastScore < 1 || item.confidence === "unsure")));
}
export function makeSession(pool: Question[], mode: Mode, length: number, seed: number): Session {
  const chosen = shuffled(pool, seed).slice(0, length || pool.length).map(q => q.id);
  const now = Date.now();
  return { id: seed, mode, ids: chosen, index: 0, answers: {}, startedAt: now,
    deadline: mode === "exam" ? now + chosen.length * 90_000 : null, finished: false };
}
export function loadSaved(raw: string | null): Saved {
  const empty: Saved = { version: 1, progress: {}, session: null };
  if (!raw) return empty;
  try {
    const value = JSON.parse(raw);
    if (value?.version !== 1 || typeof value.progress !== "object" || !value.progress) return empty;
    const confidence = (v: unknown) => ["unsure", "some", "confident"].includes(String(v));
    for (const [id, p] of Object.entries(value.progress) as [string, Progress[string]][]) {
      if (ids.has(id) && p && Number.isInteger(p.attempts) && p.attempts >= 0 && Number.isFinite(p.lastScore) && p.lastScore >= 0 && p.lastScore <= 1 && confidence(p.confidence) && typeof p.flagged === "boolean") empty.progress[id] = p;
    }
    const s = value.session;
    if (!s || !["practice", "exam", "oral"].includes(s.mode) || !Array.isArray(s.ids) || !s.ids.length || new Set(s.ids).size !== s.ids.length || !s.ids.every((id: string) => ids.has(id)) || !Number.isInteger(s.index) || s.index < 0 || s.index >= s.ids.length || !Number.isFinite(s.id) || !Number.isFinite(s.startedAt) || !(s.deadline === null || Number.isFinite(s.deadline)) || typeof s.finished !== "boolean" || !s.answers || typeof s.answers !== "object") return empty;
    const expectedKind = s.mode === "oral" ? "oral" : "choice";
    if (s.ids.some((id: string) => QUESTIONS.find(q => q.id === id)?.kind !== expectedKind)) return empty;
    for (const [id, a] of Object.entries(s.answers) as [string, Answer][]) {
      const q = QUESTIONS.find(q => q.id === id);
      if (!q || !s.ids.includes(id) || !a || !Array.isArray(a.selected) || !a.selected.every(n => Number.isInteger(n) && n >= 0 && n < q.options.length) || !Array.isArray(a.rubric) || !a.rubric.every(n => Number.isInteger(n) && n >= 0 && n < q.rubric.length) || !confidence(a.confidence) || typeof a.notes !== "string" || !Number.isFinite(a.score) || a.score < 0 || a.score > 1 || !Number.isFinite(a.seconds)) return empty;
    }
    empty.session = s;
    return empty;
  } catch { return empty; }
}
