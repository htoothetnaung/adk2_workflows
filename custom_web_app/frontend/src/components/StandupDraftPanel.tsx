import {useEffect, useState} from "react";
import {confirmStandupDraftSave, discardStandupDraft, standupDraftGraph, standupDraftStatus, startStandupDraft,
  type StandupDraft, type StandupDraftResult} from "../api/browserBenchmark";
import type {BackendGraph} from "../api/client";
import "./browserBenchmark.css";

export function StandupDraftPanel({onGraph, onClose}: {onGraph: (graph: BackendGraph) => void; onClose: () => void}) {
  const [provider, setProvider] = useState<StandupDraft["provider"]>("openai");
  const [status, setStatus] = useState<{credentials_ready: boolean; provider_keys: Record<string, boolean>}>();
  const [tasks, setTasks] = useState("");
  const [notes, setNotes] = useState("");
  const [blockers, setBlockers] = useState("");
  const [linkedItem, setLinkedItem] = useState("");
  const [consent, setConsent] = useState(false);
  const [result, setResult] = useState<StandupDraftResult>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const sessionId = result?.session_id;
    return () => {if (sessionId) void discardStandupDraft(sessionId).catch(() => undefined);};
  }, [result?.session_id]);

  useEffect(() => {
    void Promise.all([standupDraftStatus(), standupDraftGraph(provider)]).then(([s, graph]) => {setStatus(s); onGraph(graph);})
      .catch(e => setError(String(e)));
  }, []);

  async function changeProvider(value: StandupDraft["provider"]) {
    setProvider(value); setError("");
    try {onGraph(await standupDraftGraph(value));} catch (e) {setError(String(e));}
  }

  async function run() {
    setError(""); setNotice(""); setBusy(true);
    try {
      const response = await startStandupDraft({provider, tasks: tasks.split("\n").map(x => x.trim()).filter(Boolean),
        notes: notes.trim() || null, blockers: blockers.trim() || null,
        linked_item: linkedItem.trim(), provider_consent: consent});
      setResult(response);
      if (response.status !== "ready_for_review") setNotice(response.message);
    } catch (e) {setError(String(e));} finally {setBusy(false);}
  }

  async function save() {
    if (!result?.session_id || !window.confirm("This will save the standup to the Atenxion project board. Have you reviewed the screenshot and fields?")) return;
    setBusy(true); setError("");
    try {
      const response = await confirmStandupDraftSave(result.session_id);
      setNotice(response.message); setResult(undefined);
    } catch (e) {setError(String(e));} finally {setBusy(false);}
  }

  async function discard() {
    if (!result?.session_id) {setResult(undefined); return;}
    setBusy(true);
    try {const response = await discardStandupDraft(result.session_id); setNotice(response.message); setResult(undefined);}
    catch (e) {setError(String(e));} finally {setBusy(false);}
  }

  return <aside className="browser-benchmark" aria-label="Authenticated standup draft workflow">
    <header><div><span className="browser-benchmark__eyebrow">AUTHENTICATED BROWSER · ADK 2.14</span>
      <h2>Draft. Verify. Review.</h2><p>A browser Agent stages your standup; a native ClassifierNode checks the draft. It never saves without your separate confirmation.</p></div>
      <button onClick={onClose} aria-label="Close standup draft">×</button></header>
    <div className="browser-benchmark__body">
      {!result && <>
        <h3>Prepare a standup draft</h3>
        <div className="browser-benchmark__controls">
          <label>Decision provider<select value={provider} disabled={busy} onChange={e => void changeProvider(e.target.value as StandupDraft["provider"])}>
            <option value="openai">OpenAI Decisions · GPT-6 Luna</option><option value="gemini">Gemini LlmClassifier</option><option value="jev">Jev TypesafeClassifier</option>
          </select></label>
          <div className="standup-draft__readiness"><strong>Backend credentials</strong><span>Board login: {status?.credentials_ready ? "configured" : "not configured"}</span>
            <span>{provider}: {status?.provider_keys[provider] ? "key configured" : "key missing"}</span></div>
          <label>Today’s tasks · required, one per line<textarea rows={4} value={tasks} onChange={e => setTasks(e.target.value)} placeholder="Enter at least one task to include in today’s standup"/></label>
          <label>Notes / progress · optional<textarea rows={4} value={notes} onChange={e => setNotes(e.target.value)} placeholder="Leave blank to keep the current board value"/></label>
          <label>Blockers · optional<textarea rows={3} value={blockers} onChange={e => setBlockers(e.target.value)} placeholder="Leave blank to keep the current value; enter None to stage that text"/></label>
          <label>Issue or research item · optional<input value={linkedItem} onChange={e => setLinkedItem(e.target.value)} placeholder="Leave blank to keep the existing link"/></label>
        </div>
        <p className="browser-benchmark__notice"><strong>Privacy and safety:</strong> use only information you are permitted to send to the selected provider. The requested draft and observed board page go to that provider. This is live inference (GPT-6 Luna for browser actions, plus one selected classifier call per review); it is not a mock or repeated benchmark. The isolated browser session, draft, screenshot and trace are memory-only and expire within 10 minutes; they are not added to benchmark history. Only board.brillar.ai is allowed. Save/submit actions are blocked until the separate confirmation below.</p>
        <label className="standup-draft__consent"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)}/>
          I authorize sending this draft and the observed standup page to the selected provider for this run.</label>
        <div className="browser-benchmark__actions"><button className="browser-benchmark__primary" disabled={busy || !status?.credentials_ready || !status?.provider_keys[provider] || !consent || !tasks.trim()} onClick={() => void run()}>
          {busy ? "Running authenticated workflow…" : "Start draft-only workflow"}</button><button onClick={onClose}>Cancel</button></div>
      </>}
      {error && <p role="alert" className="browser-benchmark__error">{error}</p>}
      {notice && <p className="standup-draft__notice">{notice}</p>}
      {result && <>
        <div className="browser-benchmark__status"><strong>{result.status.replaceAll("_", " ")}</strong><span>Classifier route: {result.route ?? "not reached"}</span><span>Provider: {provider}</span></div>
        <p>{result.message}</p>
        {result.screenshot_data_url && <section className="standup-draft__preview"><h3>Review the actual staged form</h3><img src={result.screenshot_data_url} alt="Temporary screenshot of the unsaved standup draft"/></section>}
        <div className="browser-benchmark__replay"><section><h3>Values actually observed in the form</h3><pre>{JSON.stringify(result.observed_form_fields, null, 2)}</pre><h3>Fields claimed by the browser Agent</h3><pre>{JSON.stringify(result.proposed_fields, null, 2)}</pre></section>
          <section><h3>Typed decision</h3><pre>{JSON.stringify(result.answer_key, null, 2)}</pre><h3>ADK trace</h3><ol>{result.events.filter(e => e.node || e.type === "browser_action" || e.type === "tool_error").map((event, i) => <li key={i}>{event.node ?? event.type}{event.route ? ` → ${event.route}` : ""}{event.message ? ` · ${event.message}` : ""}</li>)}</ol></section></div>
        {result.status === "ready_for_review" && <div className="browser-benchmark__actions"><button className="browser-benchmark__primary" disabled={busy} onClick={() => void save()}>Review complete · Save standup…</button>
          <button disabled={busy} onClick={() => void discard()}>Discard draft</button><span>Saving is a separate external change and requires your confirmation.</span></div>}
        {result.status !== "ready_for_review" && <div className="browser-benchmark__actions"><button disabled={busy} onClick={() => setResult(undefined)}>Back to draft setup</button></div>}
      </>}
    </div>
  </aside>;
}
