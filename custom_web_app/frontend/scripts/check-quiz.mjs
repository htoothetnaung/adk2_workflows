import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const sourceRoot = new URL("../src/quiz/", import.meta.url);
const compile = name => ts.transpileModule(readFileSync(new URL(name, sourceRoot), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 },
}).outputText;
const dataUrl = code => `data:text/javascript;base64,${Buffer.from(code).toString("base64")}`;
const questionsUrl = dataUrl(compile("questions.ts"));
const data = await import(questionsUrl);
const engine = await import(dataUrl(compile("engine.ts").replace('from "./questions"', `from "${questionsUrl}"`)));
const { QUESTIONS, TOPICS, SOURCES } = data;
const { exactScore, shuffled, makeSession, poolFor, loadSaved, isWeak } = engine;
assert.equal(QUESTIONS.length, 64);
assert.equal(new Set(QUESTIONS.map(q => q.id)).size, QUESTIONS.length);
assert.equal(QUESTIONS.filter(q => q.kind === "choice").length, 48);
assert.equal(QUESTIONS.filter(q => q.kind === "oral").length, 16);
for (const topic of Object.keys(TOPICS)) assert.equal(QUESTIONS.filter(q => q.topic === topic).length, 8);
for (const question of QUESTIONS) {
  assert.ok(question.prompt && question.explanation && question.sources.length, question.id);
  for (const source of question.sources) assert.ok(SOURCES[source], `${question.id}: missing source ${source}`);
  if (question.kind === "choice") {
    assert.ok(question.options.length >= 4 && question.correct.length > 0, question.id);
    assert.equal(new Set(question.options).size, question.options.length, `${question.id}: duplicate option`);
    assert.equal(exactScore(question, question.correct), 1, question.id);
    assert.equal(exactScore(question, []), 0, question.id);
    for (let mask = 0; mask < 1 << question.options.length; mask++) {
      const selected = question.options.map((_, i) => i).filter(i => mask & 1 << i);
      const expected = JSON.stringify([...selected].sort()) === JSON.stringify([...question.correct].sort()) ? 1 : 0;
      assert.equal(exactScore(question, selected), expected, `${question.id}: subset ${mask}`);
    }
    assert.equal(exactScore(question, [...question.correct, question.correct[0]]), 0);
  } else assert.equal(question.rubric.length, 4);
}
// Validate that cited local evidence exists in this checkout.
for (const s of Object.values(SOURCES)) if (s.path) assert.ok(statSync(s.path).isFile(), s.path);
assert.deepEqual(shuffled([1, 2, 3, 4], 7), shuffled([1, 2, 3, 4], 7));
assert.deepEqual([...shuffled([1, 2, 3, 4], 7)].sort(), [1, 2, 3, 4]);
assert.equal(poolFor("oral", "all", {}).length, 16);
assert.equal(poolFor("exam", "all", {}).length, 48);
assert.equal(poolFor("practice", "providers", {}).length, 6);
const progress = { f1: { attempts: 1, lastScore: 0, confidence: "confident", flagged: false }, f2: { attempts: 1, lastScore: 1, confidence: "some", flagged: true } };
assert.deepEqual(poolFor("practice", "foundations", progress, true).map(q => q.id), ["f1", "f2"]);
assert.equal(isWeak({ attempts: 0, lastScore: 0, confidence: "some", flagged: false }), false);
assert.equal(isWeak({ attempts: 0, lastScore: 0, confidence: "some", flagged: true }), true);
const exam = makeSession(poolFor("exam", "all", {}), "exam", 12, 17);
assert.equal(exam.ids.length, 12);
assert.equal(exam.deadline - exam.startedAt, 12 * 90_000);
assert.equal(new Set(exam.ids).size, 12);
assert.deepEqual(loadSaved(JSON.stringify({ version: 1, progress, session: exam })).session, exam);
assert.equal(loadSaved("{invalid").session, null);
assert.equal(loadSaved(JSON.stringify({ version: 1, progress: {}, session: { ...exam, ids: ["deleted-question"] } })).session, null);
assert.equal(loadSaved(JSON.stringify({ version: 1, progress: {}, session: { ...exam, index: 200 } })).session, null);
assert.equal(loadSaved(JSON.stringify({ version: 1, progress: {}, session: { ...exam, answers: { f1: { selected: [100] } } } })).session, null);
console.log(`Verified ${QUESTIONS.length} questions, all scoring combinations, source files, filters, shuffle, exam timing and saved-state validation.`);
console.log(`Quiz source: ${fileURLToPath(sourceRoot)}`);
