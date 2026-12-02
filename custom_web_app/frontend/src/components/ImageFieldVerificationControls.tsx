import {useEffect, useRef, useState} from "react";
import {compileImageFieldVerificationGraph, fetchImageFieldVerificationSettings, type BackendGraph,
  type ImageFieldVerificationConfig, type ImageFieldVerificationSettings, type InvoiceFields} from "../api/client";
import {CLASSIFIER_MODELS} from "../classifierTypes";
import "./InnovationControls.css";

export function ImageFieldVerificationControls({applied, onApply, onDirtyChange}: {
  applied?: ImageFieldVerificationConfig; onApply: (graph: BackendGraph) => void; onDirtyChange: (dirty: boolean) => void;
}) {
  const [settings, setSettings] = useState<ImageFieldVerificationSettings>();
  const [draft, setDraft] = useState(applied);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const revision = useRef(0);
  const appliedKey = JSON.stringify(applied);
  useEffect(() => {
    let active = true;
    fetchImageFieldVerificationSettings().then(data => {
      if (active) {setSettings(data); setDraft(current => current ?? data.default_config);}
    }).catch(cause => {if (active) setError(cause instanceof Error ? cause.message : "Cannot load image verification settings");});
    return () => {active = false; revision.current += 1;};
  }, []);
  useEffect(() => {if (applied) {setDraft(applied); setError("");}}, [appliedKey]);
  const dirty = !applied || JSON.stringify(draft) !== appliedKey;
  useEffect(() => {onDirtyChange(dirty || busy);}, [dirty, busy, onDirtyChange]);
  const update = (patch: Partial<ImageFieldVerificationConfig>) => {
    revision.current += 1; setBusy(false); setError("");
    setDraft(current => current ? {...current, ...patch} : current);
  };
  async function apply() {
    if (!draft) return;
    const current = ++revision.current;
    setBusy(true); setError("");
    try {const graph = await compileImageFieldVerificationGraph(draft); if (revision.current === current) onApply(graph);}
    catch (cause) {if (revision.current === current) setError(cause instanceof Error ? cause.message : "Cannot build graph");}
    finally {if (revision.current === current) setBusy(false);}
  }
  if (!settings || !draft) return <section className="innovation-controls"><p role={error ? "alert" : "status"}>{error || "Loading image field verification…"}</p></section>;
  return <section className="innovation-controls" aria-label="Image field verification controls">
    <div className="innovation-controls__heading"><strong>10 · Verify extracted fields against the image</strong><span>{dirty ? "Draft · Apply before testing" : "Applied · ready for Test Agent"}</span></div>
    <p><b>Problem:</b> A readable invoice can still produce a wrong reference, total or currency.</p>
    <p><b>Workflow:</b> Upload image → extract or supply candidate fields → check three fields together → show supported fields or request review.</p>
    <div className="innovation-controls__inputs">
      <label>Candidate values<select value={draft.candidate_source} onChange={event => update({candidate_source: event.target.value as "agent" | "supplied"})}>
        <option value="agent">Agent extracts, then verify</option><option value="supplied">Verify supplied extraction / OCR result</option>
      </select></label>
      <label>Visual verifier<select value={draft.provider} onChange={event => {const provider = event.target.value as "openai" | "gemini"; update({provider, model: CLASSIFIER_MODELS[provider]});}}>
        <option value="openai">OpenAI Decisions</option><option value="gemini">Gemini · LlmClassifier</option>
      </select></label>
      <label>Model<input value={draft.model} disabled={draft.provider === "openai"} onChange={event => update({model: event.target.value})}/></label>
      <label>Required probability of support<input type="number" min="0.5" max="1" step="0.05" value={draft.support_threshold} onChange={event => update({support_threshold: Number(event.target.value)})}/></label>
      <button type="button" disabled={busy} onClick={() => void apply()}>{busy ? "Building graph…" : "Apply workflow"}</button>
    </div>
    {draft.candidate_source === "supplied" && <>
      <p>Enter the values produced by an extractor. With the readable synthetic invoice, change the total to 999.99 to demonstrate a mismatch. These values are cleared on page reload.</p>
      <div className="innovation-controls__inputs">{Object.entries(settings.fields).map(([key, label]) => <label key={key}>{label}<input
        value={draft.supplied_fields[key as keyof InvoiceFields] ?? ""}
        onChange={event => update({supplied_fields: {...draft.supplied_fields, [key]: event.target.value || null}})}/></label>)}
        <button type="button" onClick={() => update({supplied_fields: {invoice_number: "INV-DEMO-104", total_amount: "123.45", currency: "SGD"}})}>Fill values for readable sample</button>
      </div>
    </>}
    <small>{draft.candidate_source === "agent" ? `Extraction Agent: ${settings.worker_model}. ` : "Supplied fields bypass the extraction Agent. "}Verifier key {settings.credentials[draft.provider] ? "present (model access unverified)" : "missing"}. Review is required for a mismatch, unreadable or missing value, or support below the configured threshold. Jev image inputs remain experimental and are unavailable here.</small>
    <details><summary>What is checked and how it runs</summary>
      <p>Three Choice questions share the original image and candidate fields in one classify() call inside an ADK FunctionNode. Another FunctionNode combines the answers; native Workflow edges select supported or review. The threshold is an application policy to evaluate on your documents.</p>
      <p>Use for checking invoice/OCR results before a person or downstream system relies on them. These checks do not establish document authenticity or payment authorization.</p>
      <pre>{JSON.stringify(settings.questions, null, 2)}</pre>
    </details>
    {error && <p role="alert">{error}</p>}
  </section>;
}
