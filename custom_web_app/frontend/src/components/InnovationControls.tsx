import { useEffect, useRef, useState } from "react";
import { compileInnovationGraph, fetchClassifierProviders, fetchInnovationCatalog, type BackendGraph, type InnovationCatalog, type InnovationConfig } from "../api/client";
import { CLASSIFIER_MODELS } from "../classifierTypes";
import "./InnovationControls.css";

export function InnovationControls({applied, onApply, onDirtyChange}: {
  applied?: InnovationConfig; onApply: (graph: BackendGraph) => void; onDirtyChange: (dirty: boolean) => void;
}) {
  const [catalog, setCatalog] = useState<InnovationCatalog>();
  const [draft, setDraft] = useState<InnovationConfig>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [credentials, setCredentials] = useState<Record<string, boolean>>({});
  const revision = useRef(0);
  const appliedKey = JSON.stringify(applied);
  useEffect(() => {
    let active = true;
    fetchInnovationCatalog().then(data => {if (active) {setCatalog(data); setDraft(current => current ?? applied ?? data.default_config);}})
      .catch(() => {if (active) setError("Could not load Beyond routing catalog. Restart the updated backend.");});
    fetchClassifierProviders().then(data => {if (active) setCredentials(Object.fromEntries(data.providers.map(provider => [provider.id, provider.credentials_present])));}).catch(() => {});
    return () => {active = false; revision.current += 1;};
  }, []);
  useEffect(() => {if (applied) {setDraft(applied); setError("");}}, [appliedKey]);
  const dirty = !applied || JSON.stringify(draft) !== appliedKey;
  useEffect(() => {onDirtyChange(dirty || busy);}, [dirty, busy, onDirtyChange]);
  const update = (patch: Partial<InnovationConfig>) => {
    revision.current += 1;
    setBusy(false);
    setDraft(current => current ? {...current, ...patch} : current);
    setError("");
  };
  const apply = async () => {
    if (!draft) return;
    const current = ++revision.current;
    setBusy(true); setError("");
    try {
      const graph = await compileInnovationGraph(draft);
      if (current === revision.current) onApply(graph);
    } catch (cause) {
      if (current === revision.current) setError(cause instanceof Error ? cause.message : "Unable to build workflow");
    } finally {if (current === revision.current) setBusy(false);}
  };
  if (!catalog || !draft) return <section className="innovation-controls" aria-label="Beyond routing controls"><p role={error ? "alert" : "status"}>{error || "Loading seven research patterns…"}</p></section>;
  const pattern = catalog.patterns[draft.pattern];
  const example = pattern.cases.find(item => item.id === draft.case_id);
  return <section className="innovation-controls" aria-label="Beyond routing controls">
    <div className="innovation-controls__heading"><strong>Beyond routing · seven small experiments</strong><span>{dirty ? "Draft: Apply before Test Agent" : "Applied: ready for Test Agent"}</span></div>
    <small>Research ADK {catalog.alignment.research_runtime} · Atenxion pin {catalog.alignment.atenxion_pin ?? "unavailable"} · Not deployed · Agent worker: {catalog.worker_model}</small>
    <div className="innovation-controls__inputs">
      <label>Workflow pattern<select value={draft.pattern} onChange={event => {const key = event.target.value; update({pattern: key, case_id: catalog.patterns[key].cases[0].id});}}>
        {Object.entries(catalog.patterns).map(([key, item]) => <option key={key} value={key}>{item.title}</option>)}
      </select></label>
      <label>Synthetic input case<select value={draft.case_id} onChange={event => update({case_id: event.target.value})}>{pattern.cases.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
      <label>Classifier provider<select value={draft.provider} onChange={event => {const provider = event.target.value as InnovationConfig["provider"]; update({provider, model: CLASSIFIER_MODELS[provider]});}}>
        <option value="openai">OpenAI Decisions</option><option value="gemini">Gemini LlmClassifier</option><option value="jev">TypeSafe Jev</option>
      </select></label>
      <button type="button" disabled={busy} onClick={() => void apply()}>{busy ? "Building graph…" : "Apply workflow"}</button>
    </div>
    <p><b>Process:</b> {pattern.flow}</p><p><b>Why try it:</b> {pattern.value}</p>
    <small>Real inference, fixed synthetic evidence. Test Agent starts the selected case; chat text does not replace it. These controls define the runnable graph; arbitrary canvas edits are not compiled. No production cache, retriever, jobs or browser is connected. Counts are not a cost/speed benchmark.</small>
    <details><summary>Inspect evidence and advanced settings</summary>
      <p><b>Reusable question:</b> {pattern.question}</p>
      <div className="innovation-controls__inputs">
        <label>Model<input value={draft.model ?? CLASSIFIER_MODELS[draft.provider]} disabled={draft.provider === "openai"} onChange={event => update({model: event.target.value})}/></label>
        <label>Decision threshold<input type="number" min="0.6" max="0.99" step="0.05" value={draft.threshold} onChange={event => update({threshold: Number(event.target.value)})}/></label>
        <label>Whole-run timeout (seconds)<input type="number" min="5" max="180" value={draft.timeout_seconds} onChange={event => update({timeout_seconds: Number(event.target.value)})}/></label>
      </div>
      <p>Threshold controls Binary gates, source-selection acceptance and material-change uncertainty bands; context Scores use a fixed rubric/cap and interaction Choice has no probability gate. Each classifier call is bounded to at most 60 seconds.</p>
      <p>Selected classifier credentials: {credentials[draft.provider] === undefined ? "status unavailable" : credentials[draft.provider] ? "present; access not verified" : "missing on server"}. Generative Agent branches use the pinned OpenAI GPT-6 Luna model. Deterministic skip branches make no classifier call.</p>
      <pre>{JSON.stringify(example?.evidence, null, 2)}</pre>
    </details>
    {draft.pattern === "outcome_verification" && <p>Text/JSON page observations work with all three providers. Optional actual screenshots in Test Agent are available only for OpenAI/Gemini.</p>}
    {draft.pattern === "interaction_behaviour" && <p>This graph selects an approved phrase and UI directive; it generates no audio. Use the existing Voice decision lab tab for the separate live-voice experiment.</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
