import {useEffect, useRef, useState} from "react";
import {compileProblemGraph, fetchClassifierProviders, fetchProblemCatalog, type BackendGraph, type ProblemCatalog, type ProblemConfig} from "../api/client";
import {CLASSIFIER_MODELS} from "../classifierTypes";
import "./InnovationControls.css";

export function ProblemWorkflowControls({agentName, applied, onApply, onDirtyChange}: {
  agentName: string; applied?: ProblemConfig; onApply: (graph: BackendGraph) => void; onDirtyChange: (dirty: boolean) => void;
}) {
  // PRESENTATION DEMOS — Fetch catalog descriptions/fixtures, edit a config,
  // and compile its graph on Apply. Running it is AgentChatDrawer's separate job.
  const patternKey = agentName.slice("problem_".length);
  const matchingApplied = applied?.pattern === patternKey ? applied : undefined;
  const appliedKey = JSON.stringify(matchingApplied);
  const [catalog, setCatalog] = useState<ProblemCatalog>();
  const [draft, setDraft] = useState<ProblemConfig | undefined>(matchingApplied);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [credentials, setCredentials] = useState<Record<string, boolean>>({});
  const revision = useRef(0);
  useEffect(() => {
    let active = true;
    fetchProblemCatalog().then(data => {if (active) {setCatalog(data); setDraft(current => {
      const initial = current ?? matchingApplied ?? data.patterns[patternKey].default_config;
      return {...initial, worker_model: initial.worker_model ?? data.default_config.worker_model};
    });}})
      .catch(() => {if (active) setError("Cannot load problem workflows. Restart the updated backend.");});
    fetchClassifierProviders().then(data => {if (active) setCredentials(Object.fromEntries(data.providers.map(item => [item.id, item.credentials_present])));}).catch(() => {});
    return () => {active = false; revision.current += 1;};
  }, [agentName]);
  useEffect(() => {if (matchingApplied) {setDraft(current => ({...matchingApplied, worker_model: matchingApplied.worker_model ?? catalog?.default_config.worker_model ?? current?.worker_model ?? "openai/gpt-6-luna"})); setError("");}}, [appliedKey, catalog]);
  const dirty = !matchingApplied || JSON.stringify(draft) !== appliedKey;
  useEffect(() => {onDirtyChange(dirty || busy);}, [dirty, busy, onDirtyChange]);
  const update = (patch: Partial<ProblemConfig>) => {
    revision.current += 1; setBusy(false); setError("");
    setDraft(current => current ? {...current, ...patch} : current);
  };
  const apply = async () => {
    // This returns canvas nodes/edges from the backend; it does not run inference.
    if (!draft) return;
    const current = ++revision.current;
    setBusy(true); setError("");
    try {const graph = await compileProblemGraph(draft); if (current === revision.current) onApply(graph);}
    catch (cause) {if (current === revision.current) setError(cause instanceof Error ? cause.message : "Cannot build graph");}
    finally {if (current === revision.current) setBusy(false);}
  };
  if (!catalog || !draft) return <section className="innovation-controls"><p role={error ? "alert" : "status"}>{error || "Loading problem workflow…"}</p></section>;
  const story = catalog.patterns[patternKey];
  const evidence = story.cases.find(item => item.id === draft.case_id)?.evidence;
  const policyText = typeof evidence?.applicable_policy === "string" ? evidence.applicable_policy : null;
  const workerChoice = catalog.worker_options.find(item => item.id === draft.worker_model);
  const usesAgentWorker = patternKey !== "capability_dispatch";
  return <section className="innovation-controls" aria-label="Problem workflow controls">
    <div className="innovation-controls__heading"><strong>{story.title}</strong><span>{dirty ? "Draft · Apply before testing" : "Applied · ready for Test Agent"}</span></div>
    <p><b>Problem:</b> {story.problem}</p>
    <p><b>In plain English:</b> {story.plain_example}</p>
    <p><b>Workflow:</b> {story.flow}</p>
    <p><b>Atenxion value:</b> {story.value}</p>
    {patternKey === "opinionated" && <p><b>Long-context probe:</b> The complete local <code>presentation_workflows/fixtures/policy.txt</code> text{policyText ? ` (${policyText.length.toLocaleString()} characters)` : " is unavailable in this evidence case"} is included in the upstream node output alongside the request and transaction observation. The app does not chunk or retrieve the document; character count is not a token count or a quality claim.</p>}
    <div className="innovation-controls__inputs">
      <label>Synthetic evidence case<select value={draft.case_id} onChange={event => update({case_id: event.target.value})}>{story.cases.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
      {patternKey === "customer_tone_score" ? <label>Decision provider<input value="OpenAI Decisions · gpt-6-luna (pinned)" disabled readOnly/></label> :
        <label>Decision provider<select value={draft.provider} onChange={event => {const provider = event.target.value as ProblemConfig["provider"]; update({provider, model: CLASSIFIER_MODELS[provider]});}}>
          <option value="gemini">Gemini · LlmClassifier</option><option value="openai">OpenAI · Decisions</option><option value="jev">TypeSafe · Jev</option>
        </select></label>}
      {usesAgentWorker ? <label>Agent worker model<select value={draft.worker_model} onChange={event => update({worker_model: event.target.value})}>
        {catalog.worker_options.map(option => <option key={option.id} value={option.id}>{option.provider === "openai" ? "OpenAI Agent · " : "Gemini Agent · "}{option.id.replace("openai/", "")}{option.credentials_present ? " · key present" : " · key missing"}</option>)}
      </select></label> : null}
      <button type="button" disabled={busy} onClick={() => void apply()}>{busy ? "Building native graph…" : "Apply workflow"}</button>
    </div>
    <small>ADK {catalog.alignment.research_runtime} · Atenxion pin {catalog.alignment.atenxion_pin ?? "unavailable"} · Classifier: {draft.provider}{usesAgentWorker ? `; pinned Agent worker: ${draft.worker_model}${workerChoice?.credentials_present ? " (key present; model access still unverified)" : " (worker credential missing)"}` : "; no Agent worker is used"}. Fixed synthetic evidence, live inference; chat starts the selected case. No production actions or measured cost/speed claim.</small>
    <details><summary>Question, native primitives, input evidence and settings</summary>
      <p><b>Question:</b> {story.question}</p><p><b>Native ADK:</b> {story.primitives}</p>
      <p>ADK supplies edge input and state binding, runs Agents and selects routes. Application FunctionNodes prepare evidence and apply exact scope/expiry or audit-composition rules. No custom executor or input-source mapper.</p>
      {patternKey === "regression" ? <p>Three independent Choice questions use one classify() call in a FunctionNode, not a multi-question ClassifierNode. Its named answers feed an explicit deterministic policy and native conditional edges.</p> : patternKey === "customer_tone_score" ? <p>This workflow sends one Score question to BaseClassifier.classify() inside a native FunctionNode. The FunctionNode reads ScoreAnswer.score, maps it to a named tone route, and emits that route for native Workflow edges. This one demo is pinned to OpenAI Decisions + GPT-6 Luna for both judgment and response generation.</p> : patternKey === "capability_dispatch" ? <p>Six independent Choice questions share one input in a FunctionNode calling BaseClassifier.classify(). Another FunctionNode validates the typed values and emits a named route for native Workflow edges. The result is saved explicitly as `capability_decisions`; there is no ClassifierNode `answer_key` in this batched pattern.</p> : <p>Each ClassifierNode asks one question, saves its typed answer under answer_key, and forwards the original evidence to the selected native graph edge.</p>}
      {patternKey === "customer_tone_score" && <p><b>Use boundary:</b> The score is a cue from message wording only. It changes response style, not service priority, eligibility, or access; it is not a reliable measure of internal emotion.</p>}
      {patternKey === "capability_dispatch" && <>
        <p><b>Boundary:</b> The classifier selects closed-set capability/argument values. A FunctionNode validates that the arguments fit the selected tool. Only then do native graph edges reach deterministic read-only handlers; there are no payment/refund/write tools and no generative Agent.</p>
        <details open><summary>Six typed questions · one classifier call</summary>
          <ol>{story.decision_questions?.map(item => <li key={item.name}><b>{item.name}</b><p>{item.instructions}</p><ul>{Object.entries(item.criteria).map(([label, meaning]) => <li key={label}><code>{label}</code> — {meaning}</li>)}</ul></li>)}</ol>
        </details>
      </>}
      <div className="innovation-controls__inputs">
        <label>Classifier model<input value={draft.model ?? CLASSIFIER_MODELS[draft.provider]} disabled={draft.provider === "openai"} onChange={event => update({model: event.target.value})}/></label>
        {["opinionated", "efficiency", "evidence"].includes(patternKey) && <label>Binary threshold<input type="number" min="0.6" max="0.99" step="0.05" value={draft.threshold} onChange={event => update({threshold: Number(event.target.value)})}/></label>}
        <label>Whole-run timeout · seconds<input type="number" min="5" max="180" value={draft.timeout_seconds} onChange={event => update({timeout_seconds: Number(event.target.value)})}/></label>
      </div>
      <p>Choice routes have no native confidence threshold. Binary thresholds are policy settings, not calibrated guarantees. Selected credentials: {credentials[draft.provider] === undefined ? "status unavailable" : credentials[draft.provider] ? "present; access unverified" : "missing on server"}. {usesAgentWorker ? `Agent branches separately require ${catalog.worker_setting} access. ` : "No Agent worker credential is needed for this workflow. "}Each classifier call is capped at 60 seconds.</p>
      <pre>{JSON.stringify(evidence, null, 2)}</pre>
    </details>
    {error && <p role="alert">{error}</p>}
  </section>;
}
