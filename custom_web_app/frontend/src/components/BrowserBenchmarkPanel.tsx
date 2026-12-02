import {useEffect, useRef, useState} from "react";
import type {BackendGraph} from "../api/client";
import {browserBase, browserCancel, browserCatalog, browserGraph, browserRecent, browserRun, browserStart,
  type BrowserCatalog, type BrowserConfig, type BrowserEvent, type BrowserRun, type BrowserVariant} from "../api/browserBenchmark";
import "./browserBenchmark.css";

const terminal = new Set(["complete", "failed", "cancelled", "interrupted", "budget_exhausted"]);
const usd = (value: unknown) => typeof value === "number" ? `$${value.toFixed(6)}` : "unavailable";
const pct = (value: unknown) => typeof value === "number" ? `${(value * 100).toFixed(1)}%` : "—";
const seconds = (value: unknown) => typeof value === "number" ? `${(value / 1000).toFixed(2)}s` : "—";

export function BrowserBenchmarkPanel({config, onGraph, onClose, onActive}: {
  config?: BrowserConfig; onGraph: (graph: BackendGraph) => void; onClose: () => void; onActive: (name: string) => void;
}) {
  const [catalog, setCatalog] = useState<BrowserCatalog>();
  const [variant, setVariant] = useState<BrowserVariant>(config?.variant ?? "openai");
  const [evidence, setEvidence] = useState<"text" | "vision">(config?.evidence_mode ?? "text");
  const [mode, setMode] = useState("showcase");
  const [scenario, setScenario] = useState("books_details");
  const [allVariants, setAllVariants] = useState(false);
  const [repetitions, setRepetitions] = useState(3);
  const [budget, setBudget] = useState(5);
  const [seed, setSeed] = useState(17);
  const [source, setSource] = useState("");
  const [history, setHistory] = useState<Array<{id: string; status: string}>>([]);
  const [run, setRun] = useState<BrowserRun>();
  const [runId, setRunId] = useState("");
  const [events, setEvents] = useState<BrowserEvent[]>([]);
  const [selectedTrial, setSelectedTrial] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [starting, setStarting] = useState(false);
  const sourceRef = useRef<EventSource | undefined>(undefined);
  const onActiveRef = useRef(onActive); onActiveRef.current = onActive;
  const onGraphRef = useRef(onGraph); onGraphRef.current = onGraph;

  useEffect(() => {void Promise.all([browserCatalog(), browserRecent()]).then(([c, h]) => {
    setCatalog(c); setHistory(h);
    const active = h.find(item => !terminal.has(item.status));
    if (active) setRunId(active.id);
  }).catch(e => setError(String(e))); return () => sourceRef.current?.close();}, []);

  useEffect(() => {
    if (!runId) return;
    setEvents([]); setSelectedTrial("");
    void browserRun(runId).then(setRun).catch(e => setError(String(e)));
    const stream = new EventSource(`${browserBase}/runs/${runId}/events`);
    sourceRef.current = stream;
    stream.onmessage = message => {
      setError(old => old.startsWith("Progress stream disconnected") ? "" : old);
      const event = JSON.parse(message.data) as BrowserEvent;
      setEvents(old => old.some(item => item.seq === event.seq) ? old : [...old, event]);
      if (event.type === "adk_event" && event.node) onActiveRef.current(event.node);
      if (event.type === "trial_started") {setSelectedTrial(event.trial_id ?? "");}
      if (event.type === "trial_complete" || event.type === "run_status") {
        void browserRun(runId).then(setRun).catch(e => setError(String(e)));
      }
    };
    stream.addEventListener("done", () => {stream.close(); onActiveRef.current("");
      void browserRun(runId).then(setRun); void browserRecent().then(setHistory);});
    stream.onerror = () => {setError("Progress stream disconnected; reconnecting automatically. Saved results remain available.");};
    return () => stream.close();
  }, [runId]);

  const current = run?.trials.find(t => t.id === selectedTrial);
  const selectedVariant = current?.variant ?? events.find(e => e.type === "trial_started" && e.trial_id === selectedTrial)?.variant;
  const selectedTrack = run?.config.evidence_mode === "vision" ? "vision" : "text";
  useEffect(() => {
    if (!selectedVariant) return;
    let stale = false;
    void browserGraph({variant: selectedVariant, evidence_mode: selectedTrack, execution_scope: run?.config.mode === "replay" ? "replay" : "workflow"}).then(graph => {
      if (!stale) {onGraphRef.current(graph); setVariant(selectedVariant); setEvidence(selectedTrack);}
    }).catch(e => setError(String(e)));
    return () => {stale = true;};
  }, [selectedVariant, selectedTrack, selectedTrial, run?.config.mode]);

  async function choose(next: BrowserVariant, track: "text" | "vision", scope: "workflow" | "replay" = mode === "replay" ? "replay" : "workflow") {
    setError(""); setBusy(true);
    try {onGraph(await browserGraph({variant: next, evidence_mode: track, execution_scope: scope})); setVariant(next); setEvidence(track);}
    catch (e) {setError(String(e));} finally {setBusy(false);}
  }
  async function start() {
    if (!catalog) return;
    setError(""); setStarting(true);
    try {
      onGraph(await browserGraph({variant, evidence_mode: evidence, execution_scope: mode === "replay" ? "replay" : "workflow"}));
      const variants = allVariants ? Object.keys(catalog.variants).filter(v => !(evidence === "vision" && v === "jev") && !(mode === "replay" && v === "agent_only")) : [variant];
      const result = await browserStart({mode, case_ids: scenario === "all" ? catalog.scenarios.map(c => c.id) : [scenario],
        variants, evidence_mode: evidence, repetitions, seed, budget_usd: budget, replay_run_id: mode === "replay" ? source : null});
      setRunId(result.id); setRun(undefined);
    } catch(e) {setError(String(e));} finally {setStarting(false);}
  }
  const active = starting || (!!runId && (!run || !terminal.has(run.status)));
  const trialEvents = events.filter(e => !selectedTrial || e.trial_id === selectedTrial);
  const observationEvent = [...trialEvents].reverse().find(e => e.observation);
  const latest = observationEvent?.observation;
  const proposal = [...trialEvents].reverse().find(e => e.proposal)?.proposal;
  const progress = [...events].reverse().find(e => e.type === "progress");
  const sourceImage = current?.source_run && current.source_trial && current.screenshot
    ? `${browserBase}/artifacts/${current.source_run}/${current.source_trial}/${current.screenshot}` : null;
  const authFailure = current?.calls?.some(call => call.error_type === "AuthenticationError");

  return <aside className="browser-benchmark" aria-label="Browser decision benchmark runner">
    <header><div><span className="browser-benchmark__eyebrow">PUBLIC BROWSER RESEARCH · ADK 2.14</span>
      <h2>Act. Observe. Verify.</h2><p>An Agent browses. A verifier checks the evidence. Native graph edges decide what happens next.</p></div>
      <button onClick={onClose} aria-label="Close browser benchmark">×</button></header>
    <div className="browser-benchmark__body">
      <h3>Configure next run</h3>
      <div className="browser-benchmark__controls">
        <label>Backend graph / verifier<select disabled={active || busy} value={variant} onChange={e => void choose(e.target.value as BrowserVariant, evidence)}>
          {catalog && Object.entries(catalog.variants).map(([id, label]) => <option key={id} value={id} disabled={(evidence === "vision" && id === "jev") || (mode === "replay" && id === "agent_only")}>{label}</option>)}</select></label>
        <label>Evidence track<select disabled={active || busy} value={evidence} onChange={e => void choose(variant === "jev" ? "openai" : variant, e.target.value as "text" | "vision")}>
          <option value="text">Common DOM / text · all providers</option><option value="vision">DOM / text + screenshot · no Jev</option></select></label>
        <label>Evaluation<select disabled={active} value={mode} onChange={e => {const nextMode = e.target.value; setMode(nextMode); void choose(nextMode === "replay" && variant === "agent_only" ? "openai" : variant, evidence, nextMode === "replay" ? "replay" : "workflow"); if (nextMode !== "showcase") {setScenario("all"); setAllVariants(true);}}}>
          <option value="showcase">Live showcase · one repetition</option><option value="benchmark">Repeated benchmark</option><option value="replay">Same captured evidence · verifiers only</option></select></label>
        <label>Scenario<select disabled={active} value={scenario} onChange={e => setScenario(e.target.value)}><option value="all">All nine tasks</option>
          {catalog?.scenarios.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></label>
        <label>Estimated API budget · USD<input disabled={active} type="number" min="0.01" max="100" step="0.1" value={budget} onChange={e => setBudget(Number(e.target.value))}/></label>
        <label>Repetitions / shuffle seed<div className="browser-benchmark__pair"><input aria-label="Repetitions" disabled={active || mode === "showcase"} type="number" min="1" max="10" value={repetitions} onChange={e => setRepetitions(Number(e.target.value))}/><input aria-label="Shuffle seed" disabled={active} type="number" value={seed} onChange={e => setSeed(Number(e.target.value))}/></div></label>
        {mode === "replay" && <label>Captured source run<select value={source} onChange={e => setSource(e.target.value)}><option value="">Select saved run</option>{history.filter(h => terminal.has(h.status)).map(h => <option key={h.id} value={h.id}>{h.id.slice(0, 8)} · {h.status}</option>)}</select></label>}
        <label className="browser-benchmark__check"><input type="checkbox" checked={allVariants} disabled={active} onChange={e => setAllVariants(e.target.checked)}/>Compare all eligible variants</label>
      </div>
      <p className="browser-benchmark__notice">Actor: GPT-6 Luna · standard processing · reasoning none. Limits: 12 browser actions, 2 rejected claims, 180s per task. Only public, read-only sites; Books to Scrape is a sandbox. Jev never receives images.</p>
      <p><strong>Loaded graph:</strong> {config?.execution_scope === "replay" ? "Captured evidence → " : "Browser Agent → Execute / observe → "}{variant === "agent_only" ? "Agent's own finish claim (no verifier)" : variant === "llm_verifier" ? config?.execution_scope === "replay" ? "ordinary verifier Agent → checkpoint judgment" : "ordinary verifier Agent → finish or repair" : "native ClassifierNode → complete / incomplete / blocked"}. Close this drawer to inspect the canvas connections.</p>
      <div className="browser-benchmark__actions"><button className="browser-benchmark__primary" disabled={busy || active || !catalog} onClick={() => void start()}>{busy ? "Preparing…" : mode === "showcase" ? "Start live showcase" : mode === "benchmark" ? "Start repeated benchmark" : "Compare captured evidence"}</button>
        {active && <button onClick={() => void browserCancel(runId).catch(e => setError(String(e)))}>Cancel & save partial results</button>}
        <label>Inspect saved run<select value={runId} onChange={e => setRunId(e.target.value)} disabled={active}><option value="">Choose run</option>{history.map(h => <option key={h.id} value={h.id}>{h.id.slice(0, 8)} · {h.status}</option>)}</select></label></div>
      {error && <p role="alert" className="browser-benchmark__error">{error}</p>}
      {runId && <><div className="browser-benchmark__status"><strong>{run?.status ?? "Connecting…"}</strong><span>Saved {String(run?.config.mode ?? "run")} · {String(run?.config.evidence_mode ?? "text")}</span><span>{progress ? `Trial ${progress.index} / ${progress.total}` : "Source preflight / loading events"}</span><code>{runId.slice(0, 8)}</code></div>
        <div className="browser-benchmark__trials">{run?.trials.map(t => <button key={t.id} className={selectedTrial === t.id ? "selected" : ""} onClick={() => setSelectedTrial(t.id)}>{t.case_id} · {t.variant} · {t.grade?.success ? "PASS" : t.status}</button>)}</div>
        <div className="browser-benchmark__replay"><section><h3>{sourceImage ? "Same captured browser evidence" : "Observed browser page"}</h3>{latest && observationEvent?.trial_id ? <><img alt="Latest actual browser observation" src={`${browserBase}/artifacts/${runId}/${observationEvent.trial_id}/${latest.screenshot}`}/><p><a href={latest.url} target="_blank" rel="noreferrer">{latest.title || latest.url}</a></p></> : sourceImage ? <><img alt="Source screenshot for captured evidence comparison" src={sourceImage}/><p>{current?.evidence?.observation?.title}</p></> : <p>No browser observation yet. Source access errors appear below.</p>}</section>
          <section><h3>Native graph / browser timeline</h3><ol>{trialEvents.filter(e => ["adk_event", "browser_action", "tool_error", "error"].includes(e.type)).slice(-35).map(e => <li key={e.seq}>{e.node ?? String(e.action?.action ?? e.type)}{e.route ? ` → ${e.route}` : ""}{e.message ? ` · ${e.message}` : ""}</li>)}</ol></section></div>
        <div className="browser-benchmark__replay"><section><h3>Proposed answer</h3><pre>{JSON.stringify(current?.fields ?? current?.evidence?.proposed_answer ?? proposal ?? (current?.scope === "replay" ? "No answer proposed · initial-page negative checkpoint" : {}), null, 2)}</pre></section><section><h3>Verifier and independent grade</h3>
          {current ? <><p>{authFailure ? "OpenAI authentication failed (401). Refresh OPENAI_API_KEY; this is not an accuracy result." : current.error ?? (current.scope === "replay" ? `${current.grade?.success ? "CORRECT" : "INCORRECT"} checkpoint judgment · predicted ${current.route ?? "unavailable"} · expected ${current.gold_route ?? "unavailable"}` : `${current.grade?.success ? "PASS" : "FAIL"} · field accuracy ${pct(current.grade?.field_accuracy)}`)}</p><p>{current.scope === "replay" ? "Checkpoint evaluation" : "Whole workflow"} {seconds(current.latency_ms)}{current.scope !== "replay" ? ` · browser ${seconds(current.browser_ms)}` : ""} · estimated API {usd(current.estimated_usd)}</p><details><summary>Typed judgment + measured usage</summary><pre>{JSON.stringify(current.calls?.filter(c => c.role === "verifier") ?? {route: current.route, gold: current.gold_route}, null, 2)}</pre></details></> : <p>Judgment and independent grade appear after the trial finishes.</p>}</section></div>
        {run?.report?.summary && <section><h3>Comparison · {run.config.mode === "replay" ? "checkpoint agreement, not completed browser tasks" : "whole browser tasks"}</h3><div className="browser-benchmark__table"><table><thead><tr>{["Variant / track", "N / graded", "Success · 95% CI", "Fields", "False complete", "Median / p95", "Estimated USD / success"].map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{run.report.summary.map((row, i) => <tr key={i}><td>{String(row.variant)}<small>{String(row.scope)} · {String(row.evidence_mode)}</small></td><td>{String(row.attempts)} / {String(row.graded_attempts)}</td><td>{pct(row.success_rate)}<small>{Array.isArray(row.success_95ci) ? row.success_95ci.map(pct).join(" – ") : "unavailable"}</small></td><td>{row.scope === "replay" ? "—" : pct(row.field_accuracy)}</td><td>{String(row.false_completions)}</td><td>{seconds(row.median_ms)} / {seconds(row.p95_ms)}</td><td>{usd(row.estimated_usd)} / {usd(row.cost_per_success_usd)}</td></tr>)}</tbody></table></div><p className="browser-benchmark__notice">Measured token usage is stored per call; USD is an estimated list-price calculation. Missing usage or pricing is unavailable, never zero. Small samples cannot establish a winner. Replay compares judgments on the same captured evidence; initial-page/no-answer checkpoints are easy negatives. Collect both complete and incomplete Agent claims before drawing conclusions.</p></section>}
        <div className="browser-benchmark__actions"><a href={`${browserBase}/runs/${runId}/report.json`}>Download JSON · observations + usage</a><a href={`${browserBase}/runs/${runId}/report.csv`}>Download CSV · trial results</a></div></>}
    </div>
  </aside>;
}
