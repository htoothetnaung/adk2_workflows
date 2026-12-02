import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { fetchProblemCatalog, fetchShowcaseCatalog, runAgentChat, isProblemWorkflow, type AgentChatDecision, type AgentChatRetry, type AgentChatTrace, type InnovationConfig, type InnovationResult, type ProblemCatalog, type ProblemConfig } from "../api/client";
import { supportsClassifierImages, type ClassifierConfig } from "../classifierTypes";
import { ImageAttachments, type ImageAttachment } from "./ImageAttachments";
import type {ImageFieldVerificationConfig, ImageFieldVerificationReport} from "../api/client";
import "./ImageFieldVerification.css";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  trace?: AgentChatTrace[];
  decisions?: AgentChatDecision[];
  latencyMs?: number;
  performance?: {
    totalMs: number;
    jevMs: number;
    jevCalls: number;
    policyJevCalls: number;
    ragRerankCalls: number;
    toolSimulationMs: number;
    otherMs: number;
  };
  retries?: AgentChatRetry[];
  error?: boolean;
  failureStage?: "classifier" | "agent_worker" | "workflow" | null;
  images?: ImageAttachment[];
  innovation?: InnovationResult;
  fieldVerification?: ImageFieldVerificationReport;
};

const SUGGESTIONS: Record<string, string[]> = {
  native_dataflow_example: ["Is an instant refund guaranteed for a settled duplicate card charge, and how do I start a dispute?"],
  image_intake: ["Read the attached invoice if it is legible. Extract its reference, final payable total and currency; otherwise explain what is missing."],
  image_field_verification: ["Check each candidate invoice field against the attached image and show which values need review."],
  atenxion_bank_agent: [
    "My account is locked and I cannot log in.",
    "I was charged twice yesterday. What is the refund policy?",
    "What cashback does the Essential Credit Card offer?",
    "What is the minimum deposit for Senior Savers Flexi Fixed Deposit?",
    "Extract the total payable amount from invoice INV-104.",
  ],
  long_horizon_jev_agent: [
    "Reconcile the October supplier invoices and stop if evidence is missing.",
    "Continue the research task only while the next step is useful and safe.",
  ],
  jev_research_suite: ["Validate the retrieved evidence before answering my refund question."],
  jev_policy_workflow: ["Check this tool result and retry only if it is semantically incomplete."],
  decision_provider_chain: [
    "Run a safe research trajectory and show the typed provider decisions.",
    "Preflight a risky USD 500 refund and require approval before execution.",
    "Verify the browser cancellation screenshot and recover if the state is still active.",
    "Check the sensitive output and redact confidential data before delivery.",
  ],
  simple_classifier_jev: [
    "Show the transaction history for my account.",
    "Refund the duplicate payment on my card.",
    "What fixed deposit products are available?",
    "The API returns a 500 error when I sign in.",
  ],
  simple_classifier: [
    "Show the transaction history for my account.",
    "Please investigate the duplicate charge on my card.",
    "What fixed deposit products are available?",
  ],
  simple_classifier_gemini: [
    "Show the transaction history for my account.",
    "Refund the duplicate payment on my card.",
    "What fixed deposit products are available?",
    "The API returns a 500 error when I sign in.",
  ],
  simple_classifier_openai: [
    "Show the transaction history for my account.",
    "Refund the duplicate payment on my card.",
    "What fixed deposit products are available?",
    "The API returns a 500 error when I sign in.",
  ],
  simple_router_baseline: [
    "Show the transaction history for my account.",
    "Refund the duplicate payment on my card.",
    "What fixed deposit products are available?",
    "The API returns a 500 error when I sign in.",
  ],
};

function newSessionId() {
  return crypto.randomUUID();
}

function answerValue(answer: Record<string, unknown>) {
  const value = answer.value ?? answer.answer ?? answer.choice ?? answer.score ?? answer.probability;
  return typeof value === "object" ? JSON.stringify(value) : String(value ?? "—");
}

function prettyPayload(value: unknown) {
  if (typeof value === "string") {
    try { return JSON.stringify(JSON.parse(value), null, 2); } catch { return value; }
  }
  return JSON.stringify(value, null, 2);
}

function toolOutput(output: unknown): output is Record<string, unknown> {
  return Boolean(
    output
      && typeof output === "object"
      && !Array.isArray(output)
      && ("simulated" in output || "documents" in output || "source_text" in output || "received_evidence" in output),
  );
}

function innovationWorkSummary(work: Record<string, unknown>) {
  if (typeof work.executed_tool === "string") return `Validated and executed read-only capability: ${work.executed_tool}; ${typeof work.tool_calls === "number" ? work.tool_calls : 0} tool call(s).`;
  if (typeof work.validated_dispatch === "object" && work.validated_dispatch !== null) {
    const dispatch = work.validated_dispatch as Record<string, unknown>;
    return `Selected ${String(dispatch.capability ?? "capability")}; validation route: ${String(dispatch.route ?? "unknown")}; no tool was executed before validation.`;
  }
  if (typeof work.customer_tone === "string" && typeof work.score === "number") return `Tone route: ${work.customer_tone} · Score ${work.score.toFixed(2)} / 3. This is a wording cue, not a service-priority or eligibility signal.`;
  if (typeof work.maximum_batches === "number") return `Opened ${work.batches_opened}/${work.maximum_batches} bounded evidence batches.`;
  if (Array.isArray(work.attention_required)) return `Named audit checks requiring attention: ${work.attention_required.join(", ") || "none on the selected checks"}.`;
  if (typeof work.selected_characters === "number") return `Selected context: ${work.selected_items}/${work.eligible_items} eligible items, ${work.selected_characters}/${work.eligible_characters} characters. This is not a token count.`;
  if (typeof work.batches_opened === "number") return `Opened ${work.batches_opened}/${work.batches_available} bounded document batches; examined ${work.documents_seen}/${work.documents_available} fixture documents.`;
  if (Array.isArray(work.invalidated_components)) return `Local refresh plan: ${work.invalidated_components.join(", ") || "nothing"}. Reusable components: ${Array.isArray(work.retained_components) ? work.retained_components.join(", ") || "none" : "none"}. No production jobs ran.`;
  if (work.configured_answering_agent_skipped) return "The approved-answer branch skipped the configured answering Agent.";
  return "";
}

export function AgentChatDrawer({
  open,
  agentName,
  classifierConfig,
  innovationConfig,
  problemConfig,
  fieldVerificationConfig,
  onClose,
}: {
  open: boolean;
  agentName: string;
  classifierConfig?: ClassifierConfig;
  innovationConfig?: InnovationConfig;
  problemConfig?: ProblemConfig;
  fieldVerificationConfig?: ImageFieldVerificationConfig;
  onClose: () => void;
}) {
  const [sessionId, setSessionId] = useState(newSessionId);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [running, setRunning] = useState(false);
  const [images, setImages] = useState<ImageAttachment[]>([]);
  const [imageWorker, setImageWorker] = useState("loading worker settings…");
  const [textWorker, setTextWorker] = useState("server-configured model");
  const [problemCatalog, setProblemCatalog] = useState<ProblemCatalog>();
  const endRef = useRef<HTMLDivElement>(null);
  const identity = `${agentName}:${JSON.stringify(classifierConfig ?? null)}:${JSON.stringify(innovationConfig ?? null)}:${JSON.stringify(problemConfig ?? null)}:${JSON.stringify(fieldVerificationConfig ?? null)}`;
  const identityRef = useRef(identity);
  identityRef.current = identity;
  const requestRevision = useRef(0);
  const workbench = agentName === "decision_workbench";
  const fieldVerification = agentName === "image_field_verification";
  const imageWorkflow = agentName === "image_intake" || fieldVerification;
  const problem = isProblemWorkflow(agentName);
  const problemPattern = problem ? problemCatalog?.patterns[problemConfig?.pattern ?? agentName.slice("problem_".length)] : undefined;
  const problemCase = problemPattern?.cases.find(item => item.id === problemConfig?.case_id);
  const optionalScreenshot = workbench && innovationConfig?.pattern === "outcome_verification" && innovationConfig.provider !== "jev";
  const imageProviderAllowed = supportsClassifierImages(classifierConfig?.provider ?? "openai");
  const previousAgent = useRef(identity);
  const suggestions = useMemo(() => workbench ? ["Run the applied synthetic case and show the decisions and work performed."] : problem
    ? [typeof problemCase?.evidence.request === "string" ? problemCase.evidence.request : "Audit this recorded agent run for unsupported claims, policy violations, and missing evidence."]
    : SUGGESTIONS[agentName] ?? (agentName.startsWith("recipe_")
    ? ["Run the fixed synthetic example and show the classifier decision and selected Agent."]
    : ["Run this workflow with my request."]), [agentName, problem, problemCase, workbench]);

  useEffect(() => {
    if (["simple_classifier", "simple_router_baseline"].includes(agentName)) fetchShowcaseCatalog()
      .then(data => setTextWorker(data.alignment.text_worker_model)).catch(() => setTextWorker("server-configured model (settings unavailable)"));
    if (agentName === "image_intake") fetch(`${import.meta.env.VITE_API_BASE ?? "/api"}/image-workflows/settings`)
      .then(response => {if (!response.ok) throw new Error("settings unavailable"); return response.json();})
      .then(settings => setImageWorker(settings.worker_model))
      .catch(() => setImageWorker("server-configured worker (settings unavailable)"));
  }, [agentName]);

  useEffect(() => {
    if (!problem) {setProblemCatalog(undefined); return;}
    let active = true;
    fetchProblemCatalog().then(data => {if (active) setProblemCatalog(data);}).catch(() => {});
    return () => {active = false;};
  }, [problem, agentName]);

  useEffect(() => {
    if (previousAgent.current === identity) return;
    previousAgent.current = identity;
    setSessionId(newSessionId());
    setMessages([]);
    setDraft("");
    setImages([]);
    requestRevision.current += 1;
    setRunning(false);
  }, [identity]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, running]);

  const reset = () => {
    requestRevision.current += 1;
    setSessionId(newSessionId());
    setMessages([]);
    setDraft("");
    setImages([]);
    setRunning(false);
  };

  const send = async (text = draft) => {
    const message = text.trim();
    if (!message || running || (imageWorkflow && (!images.length || !imageProviderAllowed))) return;
    setDraft("");
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: "user", text: message, images: [...images] }]);
    setRunning(true);
    const startedIdentity = identity;
    const request = ++requestRevision.current;
    try {
      const response = await runAgentChat(agentName, {
        session_id: sessionId,
        user_id: "explorer-user",
        message,
        ...(classifierConfig ? {classifier_config: classifierConfig} : {}),
        ...(innovationConfig ? {innovation_config: innovationConfig} : {}),
        ...(problemConfig ? {problem_config: problemConfig} : {}),
        ...(fieldVerificationConfig ? {field_verification_config: fieldVerificationConfig} : {}),
        ...(imageWorkflow || optionalScreenshot ? {images} : {}),
      });
      if (request !== requestRevision.current || identityRef.current !== startedIdentity) return;
      setMessages((current) => [...current, {
        id: crypto.randomUUID(),
        role: "assistant",
        text: response.answer,
        trace: response.trace,
        decisions: response.decisions ?? response.jevDecisions,
        latencyMs: response.latencyMs,
        performance: response.performance,
        retries: response.retries,
        error: response.status === "error",
        failureStage: response.failureStage,
        innovation: response.problemResult ?? response.innovationResult,
        fieldVerification: response.fieldVerificationResult,
      }]);
    } catch (error) {
      if (request !== requestRevision.current || identityRef.current !== startedIdentity) return;
      setMessages((current) => [...current, {
        id: crypto.randomUUID(),
        role: "assistant",
        text: error instanceof Error ? error.message : "The agent run failed.",
        error: true,
      }]);
    } finally {
      if (request === requestRevision.current && identityRef.current === startedIdentity) setRunning(false);
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send();
    }
  };

  if (!open) return null;
  return (
    <>
      <button className="agent-chat__backdrop" type="button" aria-label="Close Test Agent" onClick={onClose} />
      <aside className="agent-chat" aria-label="Test Agent chat">
        <header className="agent-chat__header">
          <div>
            <p>Test Agent</p>
            <h2>{agentName.replaceAll("_", " ")}</h2>
          </div>
          <div className="agent-chat__header-actions">
            <button type="button" onClick={reset}>New chat</button>
            <button type="button" className="agent-chat__close" onClick={onClose} aria-label="Close">×</button>
          </div>
        </header>

        <div className="agent-chat__notice">
          {problem
            ? problemConfig?.pattern === "capability_dispatch"
              ? `Capability selection: case ${problemConfig?.case_id}; decision provider ${problemConfig?.provider}. One classify() call selects a closed-set capability and arguments. A deterministic FunctionNode validates them before ADK graph edges can reach a read-only handler. No Agent worker, production tool, write action, or provider fallback is used.`
              : `Problem: ${problemConfig?.pattern}. Case: ${problemConfig?.case_id}. Decision provider: ${problemConfig?.provider}. Separate Agent worker: ${problemConfig?.worker_model ?? "check the workflow settings"}. This message starts the applied synthetic evidence case; it does not replace the evidence. Native ADK runs the graph in a fresh in-memory session. No production actions or provider fallback.`
            : workbench
            ? `Beyond routing: ${innovationConfig?.pattern}, case ${innovationConfig?.case_id}, classifier ${innovationConfig?.provider}. The message starts this fixed synthetic case. Per-run ephemeral sessions; no production systems or automatic retries. Counts show actual attempted calls and Agent steps, not measured financial savings.`
            : fieldVerification
            ? `Candidate fields: ${fieldVerificationConfig?.candidate_source === "supplied" ? "your supplied extraction; no extraction Agent runs" : "an extraction Agent reads the image"}. Visual verifier: ${fieldVerificationConfig?.provider ?? "OpenAI"}. Three questions share the original image in one classify() request. A separate function routes supported values or field-specific review. Image runs are ephemeral.`
            : agentName === "image_intake"
            ? `Image intake: ${classifierConfig?.provider ?? "OpenAI"} visual gate → ${imageWorker} extraction/re-upload/review Agent. Both receive the same validated image evidence (metadata removed). Each run is ephemeral, not saved to SQLite. No payments or identity checks; no provider fallback.`
            : agentName === "simple_classifier"
            ? `One classifier (${classifierConfig?.provider ?? "default Jev"}, ${classifierConfig?.model ?? "jev-latest"}) chooses one read-only specialist (${textWorker}). Its specialist instructions and model match the Agent baseline. Apply drawer changes first; arbitrary canvas topology/Agent edits are not compiled.`
            : agentName === "simple_router_baseline"
            ? `An ordinary Intent Router Agent (${textWorker}) hands off to one specialist using its instructions. The same read-only specialist definitions are used in the classifier demo. No real banking tools or account access.`
            : agentName === "native_dataflow_example"
            ? "Native ADK plumbing: synthetic retrieval writes retrieved_evidence; FunctionNode binds that named state parameter and validates its type; ClassifierNode routes automatically and forwards the same evidence. No custom source-path mapper. Provider is selected by NATIVE_DATAFLOW_PROVIDER on the server."
            : agentName.startsWith("recipe_")
            ? "Runs a fixed synthetic research fixture through real classifier and Agent endpoints. Your chat message starts the example; it does not replace the fixture or connect a production retriever/log store."
            : "Runs the selected backend ADK2 chain. Browser-only canvas edits are not compiled into the runtime yet."}
        </div>

        <main className="agent-chat__messages">
          {problem && problemPattern && problemCase ? <section className="innovation-result agent-chat__review-case" aria-label="Case review reference">
            <strong>Review this synthetic case</strong>
            {typeof problemCase.evidence.request === "string" ? <p><b>Example user request:</b> {problemCase.evidence.request}</p> : null}
            <p><b>Classifier check, in plain English:</b> {problemPattern.question}</p>
            <p><b>Reference judgment (not sent to the classifier):</b> {problemCase.expected_judgment}</p>
            {problemConfig?.pattern === "regression" ? <>
              <p><b>ADK path:</b> FunctionNode → one <code>BaseClassifier.classify()</code> call with three questions → FunctionNode combines the named answers and routes. This is batching, not a native ClassifierNode.</p>
              <details open><summary>Three independent questions · one classifier call</summary>
                <ol>{problemPattern.decision_questions?.map(item => <li key={item.name}>
                  <b>{item.name}</b><p>{item.instructions}</p>
                  <ul>{Object.entries(item.criteria).map(([label, meaning]) => <li key={label}><code>{label}</code> — {meaning}</li>)}</ul>
                </li>)}</ol>
              </details>
              <details open><summary>Input state: recorded trace under audit</summary><pre>{JSON.stringify(problemCase.evidence, null, 2)}</pre></details>
            </> : problemConfig?.pattern === "capability_dispatch" ? <>
              <p><b>ADK path:</b> prepare request and allowed values → one FunctionNode calls <code>BaseClassifier.classify()</code> with five independent Choice questions → validate capability/arguments in code → native Workflow edge → one fixed read-only FunctionNode, or clarify/reject. This is typed capability selection, not specialist-agent routing.</p>
              <details open><summary>Typed capability and argument questions</summary>
                <ol>{problemPattern.decision_questions?.map(item => <li key={item.name}><b>{item.name}</b><p>{item.instructions}</p><ul>{Object.entries(item.criteria).map(([label, meaning]) => <li key={label}><code>{label}</code> — {meaning}</li>)}</ul></li>)}</ol>
              </details>
              <details open><summary>Request and available read-only argument values</summary><pre>{JSON.stringify(problemCase.evidence, null, 2)}</pre></details>
            </> : <details><summary>Exact fixture evidence</summary><pre>{JSON.stringify(problemCase.evidence, null, 2)}</pre></details>}
          </section> : null}
          {optionalScreenshot && <><p>Optional: attach an actual support-form screenshot. It replaces the synthetic page observation; the fixture still supplies the support-enquiry goal.</p><ImageAttachments images={images} onChange={setImages} disabled={running}/></>}
          {agentName === "image_intake" && (imageProviderAllowed ? <ImageAttachments images={images} onChange={setImages} disabled={running} fixtures/> : <p role="alert">Jev image inputs are disabled. Select OpenAI or Gemini in the classifier drawer and Apply, or Load graph to reset this older image demo.</p>)}
          {fieldVerification && <><p>Attach one invoice (a second image can show another page of that invoice), or select a sample. To demonstrate an error, choose “Verify supplied extraction” above the canvas, fill the readable sample values, change its total to 999.99, and Apply workflow.</p><ImageAttachments images={images} onChange={setImages} disabled={running} fixtures/></>}
          {messages.length === 0 ? (
            <div className="agent-chat__empty">
              <span>◎</span>
              <h3>Try the complete agent chain</h3>
              <p>{problem ? "Run the applied case below. Then close this chat, select the contrasting evidence case above the canvas, Apply workflow and test again. Inspect the exact questions, named answers and executed branch in the result. Each run is isolated." : workbench ? "Run the applied case below. To compare branches, close this chat, choose another case in Beyond routing, Apply workflow and test again. Each execution is isolated, not conversational memory." : imageWorkflow ? "First attach an image or choose a synthetic fixture, then run the chain. Model judgments are real, not preselected by the fixture." : "Messages keep the same SQLite-backed ADK session until you start a new chat."}</p>
              <div className="agent-chat__suggestions">
                {suggestions.map((suggestion) => (
                  <button type="button" key={suggestion} disabled={imageWorkflow && (!images.length || !imageProviderAllowed)} onClick={() => void send(suggestion)}>{suggestion}</button>
                ))}
              </div>
            </div>
          ) : messages.map((message) => (
            <article key={message.id} className={`agent-chat__message agent-chat__message--${message.role}${message.error ? " agent-chat__message--error" : ""}`}>
              <strong>{message.role === "user" ? "You" : problem || workbench || agentName === "native_dataflow_example" ? "Workflow result" : "Atenxion Agent"}</strong>
              <div className="agent-chat__bubble"><pre>{message.text}</pre></div>
              {message.fieldVerification && <section className="innovation-result image-field-results" aria-label="Image field verification result">
                <strong>Field verification · {message.fieldVerification.result?.route ?? "provider failed"}</strong>
                <p>{message.fieldVerification.calls.filter(call => call.status === "complete").length} completed classifier request · three named image questions. {message.fieldVerification.result ? message.fieldVerification.result.candidate_source === "supplied" ? "Verified supplied fields; extraction Agent skipped." : "Candidate fields came from the extraction Agent." : "The run stopped before producing a verified field result."}</p>
                <div className="agent-chat__decision-list">{Object.entries(message.fieldVerification.result?.field_checks ?? {}).map(([key, check]) => <section className={`agent-chat__decision image-field-card--${message.fieldVerification?.result?.review_fields.includes(key) ? "review" : "pass"}`} key={key}>
                  <div><strong>{key.replaceAll("_", " ")}</strong><span>{check.choice}</span></div>
                  <p>Candidate: {message.fieldVerification?.result?.candidate[key as keyof import("../api/client").InvoiceFields] || "(missing)"}</p>
                  <small>Probability of support: {(check.probabilities.supported * 100).toFixed(1)}% · required {((message.fieldVerification?.result?.support_threshold ?? 0) * 100).toFixed(0)}%{message.fieldVerification?.result?.review_fields.includes(key) ? " · review required" : " · check passed"}</small>
                </section>)}</div>
                {message.fieldVerification.calls.map((call, index) => <details key={index}><summary>Exact classifier input, questions and answers · call {index + 1}</summary>
                  <p>Image bytes are omitted here; the provider received the original validated pixels.</p><pre>{JSON.stringify(call, null, 2)}</pre>
                </details>)}
              </section>}
              {problem && message.error && message.failureStage ? <p className="agent-chat__timing">Failure stage: {message.failureStage === "agent_worker" ? "downstream Agent worker" : message.failureStage === "classifier" ? "decision provider" : "ADK workflow step"}. The execution trace shows the last completed node and the step that failed.</p> : null}
              {message.innovation && <section className="innovation-result" aria-label="Observed workflow work">
                <strong>What actually ran</strong>
                <p>{message.innovation.metrics.classifier_calls_completed}/{message.innovation.metrics.classifier_calls_attempted} classifier calls completed · {message.innovation.metrics.typed_questions_completed} typed answers · {message.innovation.metrics.generative_agent_steps_started} generative Agent steps started</p>
                <p>{message.innovation.metrics.classifier_elapsed_ms} ms in classifier calls · {message.latencyMs} ms whole run. Calls may contain several questions; provider retries are not counted as separate calls here.</p>
                {innovationWorkSummary(message.innovation.metrics.work) && <p>{innovationWorkSummary(message.innovation.metrics.work)}</p>}
                <details><summary>Selected result and work plan · JSON</summary><pre>{JSON.stringify(message.innovation.result ?? message.innovation.metrics.work, null, 2)}</pre></details>
                {message.innovation.calls.map((call, index) => <details key={`call-payload-${index}`} className="agent-chat__call-inspector">
                  <summary>Classifier call {index + 1} · exact input, question{call.question_names.length === 1 ? "" : "s"} and returned answer</summary>
                  <p><b>Input/evidence actually passed to the provider</b></p><pre>{prettyPayload(call.input)}</pre>
                  <p><b>Question(s) actually asked</b></p><pre>{JSON.stringify(call.questions, null, 2)}</pre>
                  <p><b>Provider answer(s)</b></p><pre>{JSON.stringify(call.answers, null, 2)}</pre>
                </details>)}
              </section>}
              {message.images?.length ? <div className="image-attachments__previews">{message.images.map((image, index) => <figure key={index}><img alt={`Submitted image ${index + 1}`} src={`data:${image.mime_type};base64,${image.data_base64}`}/></figure>)}</div> : null}
              {message.decisions && message.decisions.length > 0 ? (
                <details className="agent-chat__details" open>
                  <summary>{workbench ? "Typed decision calls" : agentName === "decision_provider_chain" ? "Provider decisions · OpenAI + Gemini" : agentName.startsWith("simple_classifier") || agentName === "image_intake" || agentName === "native_dataflow_example" ? "Typed classifier decision" : "Typed decisions"} · {message.decisions.length}</summary>
                  <div className="agent-chat__decision-list">
                    {message.decisions.map((decision, index) => (
                      <section key={`${decision.node}-${index}`} className="agent-chat__decision">
                        <div><strong>{decision.node}</strong><span>{String(decision.route ?? decision.status ?? "completed")}</span></div>
                        <small>{decision.model ?? "Classifier"}{decision.latencyMs ? ` · ${decision.latencyMs} ms` : ""}</small>
                        {Object.entries(decision.answers ?? {}).map(([id, answer]) => (
                          <div key={id}>
                            <p><b>{id}</b><span>{answerValue(answer)}</span></p>
                            {answer.probabilities && typeof answer.probabilities === "object" ? <small>{Object.entries(answer.probabilities).map(([label, probability]) => `${label}: ${typeof probability === "number" ? `${(probability * 100).toFixed(1)}%` : String(probability)}`).join(" · ")}</small> : null}
                          </div>
                        ))}
                      </section>
                    ))}
                  </div>
                </details>
              ) : null}
              {message.performance && !["native_dataflow_example", "simple_classifier", "simple_classifier_jev", "simple_classifier_openai", "simple_classifier_gemini", "image_intake"].includes(agentName) && !agentName.startsWith("recipe_") ? (
                <p className="agent-chat__timing">
                  {`Timing · ${message.performance.totalMs} ms total · ${agentName === "decision_provider_chain" ? "decision providers" : "Jev"} ${message.performance.jevMs} ms (${message.performance.policyJevCalls} policy checks, ${message.performance.ragRerankCalls} RAG passages) · tool simulation ${message.performance.toolSimulationMs} ms · other model/ADK ${message.performance.otherMs} ms`}
                </p>
              ) : null}
              {message.retries && message.retries.length > 0 ? (
                <p className="agent-chat__recovery">
                  Jev node recovery · {message.retries.length} local retry{message.retries.length === 1 ? "" : "ies"}
                  {message.retries.map((retry, index) => (
                    <span key={`${retry.target}-${index}`}>{` ${retry.target ?? "node"} attempt ${retry.attempt ?? "?"}/${retry.max_attempts ?? "?"}${retry.exhausted ? " (review)" : ""}`}</span>
                  ))}
                </p>
              ) : null}
              {message.trace && message.trace.length > 0 ? (
                <details className="agent-chat__details">
                  <summary>Execution trace · {message.trace.length} events · {message.latencyMs} ms</summary>
                  <ol className="agent-chat__trace">
                    {message.trace.map((event) => (
                      <li key={event.id}>
                        <strong>{event.node}</strong>
                        {event.route !== undefined && event.route !== null ? <span className="agent-chat__route">{String(event.route)}</span> : null}
                        <small>{event.summary}</small>
                      </li>
                    ))}
                  </ol>
                </details>
              ) : null}
              {message.trace?.filter((event) => toolOutput(event.output)).length ? (
                <details className="agent-chat__details">
                  <summary>Evidence &amp; tool results</summary>
                  <div className="agent-chat__tool-results">
                    {message.trace.filter((event) => toolOutput(event.output)).map((event) => (
                      <section key={`${event.id}-tool`}>
                        <strong>{event.node}</strong>
                        <pre>{JSON.stringify(event.output, null, 2)}</pre>
                      </section>
                    ))}
                  </div>
                </details>
              ) : null}
            </article>
          ))}
          {running ? <div className="agent-chat__running"><i /><i /><i /><span>Running ADK2 chain…</span></div> : null}
          <div ref={endRef} />
        </main>

        <footer className="agent-chat__composer">
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Message the selected agent chain…"
            rows={3}
            disabled={running}
          />
          <div>
            <small>Enter to send · Shift+Enter for a new line</small>
            <button type="button" onClick={() => void send()} disabled={running || !draft.trim() || (imageWorkflow && (!images.length || !imageProviderAllowed))}>Send</button>
          </div>
        </footer>
      </aside>
    </>
  );
}
