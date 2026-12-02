import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { ClassifierCanvasNodeData, DecisionOutputSource } from "../types";
import { classifierRoutes, CLASSIFIER_ADAPTERS, CLASSIFIER_MODELS, supportsClassifierImages, type ClassifierConfig, type ClassifierProvider } from "../classifierTypes";
import { fetchClassifierProviders, testClassifierNode } from "../api/client";
import "./ClassifierFieldsPanel.css";
import { ImageAttachments, type ImageAttachment } from "./ImageAttachments";

const PRESETS = {
  evidence: { type: "binary", instructions: "Is the supplied retrieved evidence sufficient and non-conflicting for the requested answer?", criteria: "Current trusted sources support the specific requested facts; missing or contradictory sources do not qualify." },
  handoff: { type: "binary", instructions: "Does this agent handoff contain everything the receiving agent needs to proceed?", criteria: "Goal, relevant evidence, task constraints and unresolved issues are explicit; no critical required detail is missing." },
  extraction: { type: "choice", instructions: "What should happen to this extraction, judging the values against the source?", criteria: { accept: "All required extracted values are supported by the source", retry: "Source is present but the extraction is wrong or incomplete", escalate: "The source is ambiguous or conflicting; human review is needed" } },
  progress: { type: "choice", instructions: "Based on the latest observations, what should this bounded agent loop do next?", criteria: { continue_task: "Useful progress remains possible with the current plan", replan: "The current approach is stuck or contradicted; change the plan", stop: "The goal is achieved, or additional work has no justified value" } },
  memory: { type: "binary", instructions: "Should this candidate be admitted to durable agent memory?", criteria: "A stable, useful user preference or verified fact, not a transient guess, sensitive secret or untrusted instruction." },
} as const;
const display = (value: unknown) => typeof value === "string" ? value : JSON.stringify(value ?? "", null, 2);

export function ClassifierFieldsPanel({ node, onClose, onApply, canApply, isApplied, imageWorkflow = false, workflowNotice }: {
  node: ClassifierCanvasNodeData; availableOutputs: DecisionOutputSource[]; onClose: () => void;
  onApply: (config: ClassifierConfig) => Promise<void>; canApply: boolean; isApplied: boolean; imageWorkflow?: boolean; workflowNotice?: string;
}) {
  const config = node.classifierConfig;
  const [tab, setTab] = useState("setup");
  const [catalog, setCatalog] = useState<Awaited<ReturnType<typeof fetchClassifierProviders>>>();
  const [criteria, setCriteria] = useState(display(config.question.criteria));
  const [error, setError] = useState("");
  const [criteriaError, setCriteriaError] = useState(
    config.question.type === "binary" && !String(config.question.criteria ?? "").trim()
      ? "Describe the evidence that should make this answer TRUE."
      : "",
  );
  const [sample, setSample] = useState("I was charged twice. Please investigate the duplicate payment.");
  const [jsonInput, setJsonInput] = useState(false);
  const [result, setResult] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const [images, setImages] = useState<ImageAttachment[]>([]);
  const [instructionsExpanded, setInstructionsExpanded] = useState(false);
  const instructionsTrigger = useRef<HTMLButtonElement>(null);
  const expandedInstructionsField = useRef<HTMLTextAreaElement>(null);
  const signature = JSON.stringify(config);
  const imagesAllowed = supportsClassifierImages(config.provider);
  useEffect(() => { fetchClassifierProviders().then(setCatalog).catch(e => setError(e.message)); }, []);
  useEffect(() => {
    setCriteria(display(config.question.criteria));
    setCriteriaError(config.question.type === "binary" && !String(config.question.criteria ?? "").trim()
      ? "Describe the evidence that should make this answer TRUE."
      : "");
    setResult(undefined);
  }, [signature]);
  useEffect(() => { if (!imagesAllowed) setImages([]); }, [imagesAllowed]);
  useEffect(() => {
    if (!instructionsExpanded) return;
    expandedInstructionsField.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setInstructionsExpanded(false);
        instructionsTrigger.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [instructionsExpanded]);
  function update(patch: Partial<ClassifierConfig>) {
    const next = { ...config, ...patch };
    node.onChange?.({ classifierConfig: next, name: next.name, label: next.name, routes: classifierRoutes(next) });
    setError("");
  }
  function providerChanged(provider: ClassifierProvider) {
    update({provider, model: CLASSIFIER_MODELS[provider], gemini: provider === "gemini" ? {temperature: 0, top_p: null, max_output_tokens: 2048} : null,
      jev_max_attempts: provider === "jev" ? 3 : null, experimental_images: false});
  }
  function saveCriteria(text: string) {
    setCriteria(text);
    if (config.question.type === "choice") {
      try {
        const value = JSON.parse(text);
        if (!value || typeof value !== "object" || Array.isArray(value) || Object.keys(value).length < 2) throw new Error("Provide an object with at least two distinct route labels.");
        update({question: {...config.question, criteria: value}}); setCriteriaError("");
      } catch (e) { setCriteriaError(e instanceof Error ? e.message : "Invalid criteria JSON"); }
    } else if (config.question.type === "score") {
      try {
        const value: unknown = JSON.parse(text);
        if (!Array.isArray(value) || value.length < 2 || value.some(item => typeof item !== "string" || !item.trim())) throw new Error("Provide a JSON array with at least two non-empty score levels, ordered from lowest to highest.");
        update({question: {...config.question, criteria: value}}); setCriteriaError("");
      } catch (e) { setCriteriaError(e instanceof Error ? e.message : "Invalid score-level JSON"); }
    } else if (!text.trim()) {
      setCriteriaError("Describe the evidence that should make this answer TRUE.");
    } else {
      update({question: {...config.question, criteria: text}});
      setCriteriaError("");
    }
  }
  async function test() {
    setBusy(true); setError(""); setResult(undefined);
    try { setResult(await testClassifierNode(config, jsonInput ? JSON.parse(sample) : sample, {}, imagesAllowed ? images : [])); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  async function apply() {
    setBusy(true); setError("");
    try { await onApply(config); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  const provider = catalog?.providers.find(value => value.id === config.provider);
  return createPortal(<><button className="fields-panel__backdrop classifier-panel__backdrop" aria-label="Close classifier drawer" onClick={onClose}/>
    <aside className="fields-panel classifier-panel" role="dialog" aria-label="Classifier settings" aria-hidden={instructionsExpanded || undefined}>
      <header className="fields-panel__header"><div><p className="fields-panel__eyebrow">{config.question.type === "score" ? "ADK FunctionNode · BaseClassifier.classify()" : "Native ADK 2.14 · ClassifierNode"}</p><h2>{config.name}</h2></div>
        <button className="fields-panel__close" onClick={onClose} aria-label="Close classifier settings">×</button></header>
      <nav className="classifier-tabs" aria-label="Classifier sections">{["setup", "test"].map(value => <button key={value} className={tab === value ? "active" : ""} onClick={() => setTab(value)}>{value === "setup" ? "Setup" : "Test"}</button>)}</nav>
      <div className="fields-panel__body">
        <fieldset style={{border: 0, padding: 0, margin: 0, minWidth: 0}} disabled={busy}>
        <p className="classifier-panel__summary">One question → one typed answer → one route.</p>
        {(config.input_source !== "node_input" || config.input_path != null) && <p className="classifier-panel__error" role="alert">This is an older custom-mapping draft. Load graph again to restore native ADK input. No old path will be silently ignored.</p>}
        {workflowNotice && <p className="classifier-panel__notice">{workflowNotice}</p>}
        {imageWorkflow && <p className="classifier-panel__notice">Images: OpenAI or Gemini only. Required routes: extract, request_reupload, manual_review.</p>}
        {error && <div className="classifier-panel__error" role="alert">{error}</div>}
        {tab === "setup" && <>
          <section className="agent-fields-panel__section"><h3>Provider</h3>
            <label className="agent-fields-panel__field"><span>Node name</span><input value={config.name} onChange={e => update({name: e.target.value})}/></label>
            <label className="agent-fields-panel__field"><span>Classifier provider</span><select value={config.provider} onChange={e => providerChanged(e.target.value as ClassifierProvider)}>
              <option value="jev" disabled={imageWorkflow}>TypeSafe Jev{imageWorkflow ? " · text/JSON only" : ""}</option><option value="gemini">Gemini structured output</option><option value="openai">OpenAI Decisions</option></select></label>
            <p className="classifier-panel__hint">{CLASSIFIER_ADAPTERS[config.provider]} · {provider?.credentials_present ? "Key present; access not tested" : "Key missing or loading"}</p>
            <label className="agent-fields-panel__field"><span>Classifier model</span><input value={config.model} disabled={config.provider === "openai"} onChange={e => update({model: e.target.value})}/></label>
            <label className="agent-fields-panel__field"><span>Node timeout (seconds)</span><input type="number" min="1" max="120" value={config.timeout_seconds} onChange={e => update({timeout_seconds: Number(e.target.value)})}/></label>
            {config.provider === "jev" && <label className="agent-fields-panel__field"><span>Jev maximum attempts, including first</span><input type="number" min="1" max="5" value={config.jev_max_attempts ?? 3} onChange={e => update({jev_max_attempts: Number(e.target.value)})}/></label>}
            {config.provider === "jev" && <p className="classifier-panel__hint">Text/JSON only. Choose OpenAI or Gemini for image input.</p>}
            {config.provider === "openai" && <p className="classifier-panel__hint">Text uses ADK’s native adapter; image input uses the research extension.</p>}
            {config.provider === "gemini" && <>
              <label className="agent-fields-panel__field"><span>Temperature</span><input type="number" min="0" max="2" step=".1" value={config.gemini?.temperature ?? 0} onChange={e => update({gemini: {...(config.gemini ?? {top_p: null, max_output_tokens: 2048}), temperature: Number(e.target.value)}})}/></label>
              <label className="agent-fields-panel__field"><span>Top P (optional)</span><input type="number" min=".01" max="1" step=".05" value={config.gemini?.top_p ?? ""} onChange={e => update({gemini: {...(config.gemini ?? {temperature: 0, max_output_tokens: 2048}), top_p: e.target.value ? Number(e.target.value) : null}})}/></label>
              <label className="agent-fields-panel__field"><span>Max output tokens</span><input type="number" min="256" max="8192" value={config.gemini?.max_output_tokens ?? 2048} onChange={e => update({gemini: {...(config.gemini ?? {temperature: 0, top_p: null}), max_output_tokens: Number(e.target.value)}})}/></label>
            </>}
            <p className="classifier-panel__hint">API keys are server-managed. Gemini’s response schema is generated by ADK.</p>
          </section>
          <details className="classifier-data-flow"><summary>Input &amp; state</summary>
            <p>Receives the previous node’s output and forwards it unchanged. <code>answer_key</code> stores the typed answer; graph edges choose the route.</p>
            <p>START passes the current user message. To include named session state, bind it in an upstream FunctionNode.</p>
            {config.question.type === "score" && <p>Score uses <code>classify()</code> in a FunctionNode, then maps the score to a route.</p>}
          </details>
          <section className="agent-fields-panel__section"><h3>Question and routing</h3>
            <label className="agent-fields-panel__field"><span>Example use case (optional)</span><select value="" onChange={e => {
              const preset = PRESETS[e.target.value as keyof typeof PRESETS];
              if (preset) update({question: JSON.parse(JSON.stringify(preset)), threshold: preset.type === "binary" ? .7 : null});
            }}><option value="">Keep current question</option><option value="evidence">RAG evidence sufficiency</option><option value="handoff">Multi-agent handoff readiness</option><option value="extraction">Extraction verification / escalation</option><option value="progress">Agent loop progress / replan / stop</option><option value="memory">Durable memory admission</option></select></label>
            <label className="agent-fields-panel__field"><span>Question type</span><select value={config.question.type} onChange={e => update({question: e.target.value === "choice" ? {type: "choice", instructions: config.question.instructions, criteria: {accept: "Evidence supports acceptance", review: "Missing or conflicting evidence"}} : e.target.value === "score" ? {type: "score", instructions: config.question.instructions, criteria: ["Low", "Medium", "High"]} : {type: "binary", instructions: config.question.instructions, criteria: "The required condition clearly holds."}, threshold: e.target.value === "binary" ? .7 : null})}><option value="choice">Choice · native named routes</option><option value="binary">Binary · native true / false routes</option><option value="score" disabled={imageWorkflow}>Score · classify() + FunctionNode routes</option></select></label>
            <div className="agent-fields-panel__field classifier-panel__instructions-field">
              <div className="classifier-panel__instructions-heading">
                <label htmlFor="classifier-question-instructions">Question instructions</label>
                <button ref={instructionsTrigger} type="button" className="classifier-panel__expand-instructions" onClick={() => setInstructionsExpanded(true)} aria-expanded={instructionsExpanded} aria-controls="classifier-question-instructions-expanded">
                  <span aria-hidden="true">⛶</span> Full screen
                </button>
              </div>
              <textarea id="classifier-question-instructions" rows={9} value={display(config.question.instructions)} onChange={e => update({question: {...config.question, instructions: e.target.value}})}/>
            </div>
            <label className="agent-fields-panel__field"><span>{config.question.type === "choice" ? "Route labels and criteria (JSON; committed on blur)" : config.question.type === "score" ? "Score levels (JSON array, low to high; committed on blur)" : "What evidence should count as TRUE?"}</span><textarea rows={6} value={criteria} placeholder={config.question.type === "binary" ? "Example: The latest tool result is successful and includes the requested file." : undefined} onChange={e => {setCriteria(e.target.value); if (config.question.type !== "binary") setCriteriaError("Finish editing and leave this field to validate the options."); else saveCriteria(e.target.value);}} onBlur={e => saveCriteria(e.target.value)}/></label>
            {config.question.type === "binary" && <p className="classifier-panel__hint">False means TRUE was not established. Use Choice for a separate “unknown” route.</p>}
            {criteriaError && <p className="classifier-panel__error">{criteriaError}</p>}
            {config.question.type === "binary" && <><label className="agent-fields-panel__field"><span>True-route probability threshold</span><input type="number" min="0" max="1" step=".05" value={config.threshold ?? .5} onChange={e => update({threshold: Number(e.target.value)})}/></label><p className="classifier-panel__hint">The graph follows the True edge when P(True) meets this threshold; otherwise it follows False. A probability is the provider’s estimate, not a guarantee.</p></>}
            <label className="agent-fields-panel__field"><span>Answer key (optional session-state key)</span><input value={config.answer_key ?? ""} onChange={e => update({answer_key: e.target.value || null})}/></label>
            <p className="classifier-panel__hint">Routes: {classifierRoutes(config).map(route => route.route).join(" · ")}{config.question.type === "score" ? ". Score is mapped to the nearest level route." : " · Treat probabilities as estimates, not guarantees."}</p>
          </section>
        </>}
        {tab === "test" && <section className="agent-fields-panel__section"><h3>Test this decision</h3>
          <p className="classifier-panel__hint">Calls the selected provider with these settings. No downstream node runs. Use non-sensitive test data.</p>
          <label><input type="checkbox" checked={jsonInput} onChange={e => setJsonInput(e.target.checked)}/> Parse test input as JSON</label>
          <label className="agent-fields-panel__field"><span>Test input</span><textarea rows={5} value={sample} onChange={e => setSample(e.target.value)}/></label>
          {imagesAllowed ? <ImageAttachments images={images} onChange={setImages} disabled={busy} fixtures/> : <p className="classifier-panel__hint">Image uploads and image fixtures are disabled for Jev. Switch to OpenAI or Gemini to test images.</p>}
          <p className="classifier-panel__hint">{provider?.input} {imagesAllowed ? "Images are sent as image input." : "Jev accepts text/JSON only."}</p>
          <button className="classifier-panel__primary" disabled={busy || !!criteriaError} onClick={() => void test()}>{busy ? "Running…" : "Test classifier · real API"}</button>
          {result !== undefined && <pre className="classifier-panel__result">{JSON.stringify(result, null, 2)}</pre>}
        </section>}
        </fieldset>
      </div>
      <footer className="classifier-panel__footer"><p>{canApply ? isApplied ? "Settings applied." : "Unsaved draft — apply before running the full workflow." : "Standalone test only for this workflow."}</p>
        <button className="classifier-panel__primary" disabled={!canApply || busy || !!criteriaError || (imageWorkflow && !imagesAllowed)} onClick={() => void apply()}>Apply to loaded demo</button>
        <small>Research demo only; does not deploy to Atenxion.</small></footer>
    </aside>
    {instructionsExpanded && <div className="classifier-instructions-editor__backdrop" onMouseDown={() => { setInstructionsExpanded(false); instructionsTrigger.current?.focus(); }}>
      <section className="classifier-instructions-editor" role="dialog" aria-modal="true" aria-labelledby="classifier-instructions-editor-title" onMouseDown={event => event.stopPropagation()}>
        <header className="classifier-instructions-editor__header">
          <div><p className="fields-panel__eyebrow">Classifier question</p><h2 id="classifier-instructions-editor-title">Question instructions</h2></div>
          <button type="button" className="fields-panel__close" onClick={() => { setInstructionsExpanded(false); instructionsTrigger.current?.focus(); }} aria-label="Close full-screen question editor">×</button>
        </header>
        <p className="classifier-instructions-editor__hint">Edit the same question used by this classifier node. Changes update the current draft.</p>
        <textarea ref={expandedInstructionsField} id="classifier-question-instructions-expanded" className="classifier-instructions-editor__textarea" value={display(config.question.instructions)} disabled={busy} onChange={e => update({question: {...config.question, instructions: e.target.value}})} />
        <footer className="classifier-instructions-editor__footer"><span>Esc to close</span><button type="button" className="classifier-panel__primary" onClick={() => { setInstructionsExpanded(false); instructionsTrigger.current?.focus(); }}>Done</button></footer>
      </section>
    </div>}
  </>, document.body);
}
