import type { DecisionCanvasNodeData, DecisionQuestion, DecisionPolicyRule, DecisionStateMapping, ModelFieldsResponse } from "../types";
import type { ClassifierConfig } from "../classifierTypes";
import type { ImageAttachment } from "../components/ImageAttachments";

const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";

type ShowcaseStory = {title: string; input: string; decision: string; work: string; takeaway: string; boundary: string};
export type InnovationConfig = {
  pattern: string; case_id: string; provider: "jev" | "gemini" | "openai";
  model: string | null; threshold: number; timeout_seconds: number;
};
export type InnovationCatalog = {
  patterns: Record<string, {title: string; question: string; flow: string; value: string;
    cases: Array<{id: string; label: string; evidence: Record<string, unknown>; expected_judgment?: string}>}>;
  default_config: InnovationConfig; notice: string; worker_setting: string; worker_model: string;
  alignment: {research_runtime: string; atenxion_pin: string | null};
};
export type InnovationResult = {
  result: Record<string, unknown> | null;
  metrics: {classifier_calls_attempted: number; classifier_calls_completed: number;
    typed_questions_completed: number; classifier_elapsed_ms: number; generative_agent_steps_started: number;
    work: Record<string, unknown>};
  calls: Array<{input: unknown; question_names: string[]; questions: Record<string, unknown>; answers: Record<string, unknown>; status: string; latencyMs: number}>;
};
export type ProblemConfig = InnovationConfig & {worker_model: string};
export type ProblemCatalog = Omit<InnovationCatalog, "patterns" | "default_config"> & {
  default_config: ProblemConfig;
  patterns: Record<string, InnovationCatalog["patterns"][string] & {
    problem: string; plain_example: string; primitives: string; agent_name: string; default_config: ProblemConfig;
    cases: Array<{id: string; label: string; evidence: Record<string, unknown>; expected_judgment: string}>;
    decision_questions?: Array<{name: string; instructions: string; criteria: Record<string, string>}>;
  }>;
  worker_options: Array<{id: string; provider: "openai" | "gemini"; credentials_present: boolean}>;
};
export const PROBLEM_WORKFLOWS = ["opinionated", "efficiency", "uncertainty", "evidence", "verification", "regression", "customer_tone_score", "capability_dispatch"] as const;
export function isProblemWorkflow(agent: string) {return PROBLEM_WORKFLOWS.some(pattern => agent === `problem_${pattern}`);}
export function fetchProblemCatalog(): Promise<ProblemCatalog> {return fetchJson("/problems/catalog");}
export function compileProblemGraph(config: ProblemConfig): Promise<BackendGraph> {
  return fetchJson("/problems/graph", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(config)});
}
export function fetchInnovationCatalog(): Promise<InnovationCatalog> { return fetchJson("/innovation/catalog"); }
export function compileInnovationGraph(config: InnovationConfig): Promise<BackendGraph> {
  return fetchJson("/innovation/graph", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(config)});
}
export function fetchShowcaseCatalog(): Promise<{stories: Record<string, ShowcaseStory>; recipe_stories: Record<string, ShowcaseStory>; alignment: {
  research_pin: string | null; research_runtime: string; atenxion_pin: string | null; production_integrated: boolean; notice: string; text_worker_model: string;
}}> {
  return fetchJson("/showcase");
}
const STREAM_API_BASE =
  import.meta.env.VITE_STREAM_API_BASE ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000/api" : API_BASE);

export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  const body = await response.text();
  let payload: unknown = null;
  try {
    payload = body ? JSON.parse(body) : null;
  } catch {
    const snippet = body.trim().slice(0, 240);
    throw new Error(
      `Backend returned non-JSON (${response.status}) for ${path}: ${snippet || "empty response"}`,
    );
  }
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? (() => {
            const detail = (payload as {detail?: unknown}).detail;
            return Array.isArray(detail) ? detail.map(item => `${item.loc?.join(".") ?? "config"}: ${item.msg ?? "invalid value"}`).join("; ") : String(detail);
          })()
        : body;
    throw new Error(detail || `Request failed: ${response.status}`);
  }
  return payload as T;
}

export function fetchAgentFields(): Promise<ModelFieldsResponse> {
  return fetchJson<ModelFieldsResponse>("/adk-models/fields/agent");
}

export function fetchEventFields(): Promise<ModelFieldsResponse> {
  return fetchJson<ModelFieldsResponse>("/adk-models/fields/event");
}

export type BackendGraph = {
  fieldVerificationConfig?: ImageFieldVerificationConfig;
  problemConfig?: ProblemConfig;
  browserConfig?: import("./browserBenchmark").BrowserConfig;
  innovationConfig?: InnovationConfig;
  agentName: string;
  rootName: string;
  nodes: Array<{
    id: string;
    type?: string;
    position: { x: number; y: number };
    data: Record<string, unknown>;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    label?: string | null;
    type?: string;
    animated?: boolean;
  }>;
};

export function fetchAgentGraph(agentName: string): Promise<BackendGraph> {
  return fetchJson<BackendGraph>(`/agents/${encodeURIComponent(agentName)}/graph`);
}

export type AgentChatTrace = {
  id: string;
  author?: string | null;
  node: string;
  path?: string;
  route?: string | boolean | null;
  text?: string | null;
  output?: unknown;
  summary: string;
  error?: string | null;
  timestamp?: number;
};

export type AgentChatDecision = {
  node: string;
  route?: string | boolean | null;
  status?: string | null;
  matchedRule?: string | null;
  answers: Record<string, Record<string, unknown>>;
  model?: string | null;
  latencyMs?: number | null;
  warnings?: string[];
  retry?: Record<string, unknown> | null;
};

export type AgentChatRetry = {
  target?: string;
  attempt?: number;
  max_attempts?: number;
  exhausted?: boolean;
};

export type AgentChatResponse = {
  fieldVerificationResult?: ImageFieldVerificationReport;
  problemResult?: InnovationResult;
  innovationResult?: InnovationResult;
  status: "complete" | "error";
  agentName: string;
  sessionId: string;
  answer: string;
  trace: AgentChatTrace[];
  decisions?: AgentChatDecision[];
  jevDecisions: AgentChatDecision[];
  latencyMs: number;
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
  errors: string[];
  failureStage?: "classifier" | "agent_worker" | "workflow" | null;
};

export function runAgentChat(
  agentName: string,
  body: { session_id: string; user_id?: string; message: string; classifier_config?: ClassifierConfig; innovation_config?: InnovationConfig; problem_config?: ProblemConfig; field_verification_config?: ImageFieldVerificationConfig; images?: ImageAttachment[] },
): Promise<AgentChatResponse> {
  return fetchJson(`/agents/${encodeURIComponent(agentName)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function compileClassifierGraph(config: ClassifierConfig): Promise<BackendGraph> {
  return fetchJson("/classifiers/graph", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(config) });
}
export function compileImageGraph(config: ClassifierConfig): Promise<BackendGraph> {
  return fetchJson("/image-workflows/graph", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(config)});
}
export type InvoiceFields = {invoice_number: string | null; total_amount: string | null; currency: string | null};
export type ImageFieldVerificationConfig = {
  provider: "openai" | "gemini"; model: string; candidate_source: "agent" | "supplied";
  supplied_fields: InvoiceFields; support_threshold: number; timeout_seconds: number;
};
export type ImageFieldVerificationReport = {
  result: null | {route: "supported" | "review"; candidate: InvoiceFields;
    field_checks: Record<string, {choice: string; probabilities: Record<string, number>; confidence?: number | null}>;
    review_fields: string[]; candidate_source: "agent" | "supplied"; support_threshold: number; answer: string};
  calls: InnovationResult["calls"];
};
export type ImageFieldVerificationSettings = {
  default_config: ImageFieldVerificationConfig; worker_model: string; fields: Record<string, string>;
  questions: Record<string, unknown>; credentials: Record<string, boolean>;
};
export function fetchImageFieldVerificationSettings(): Promise<ImageFieldVerificationSettings> {
  return fetchJson("/image-field-verification/settings");
}
export function compileImageFieldVerificationGraph(config: ImageFieldVerificationConfig): Promise<BackendGraph> {
  return fetchJson("/image-field-verification/graph", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(config)});
}
export function fetchClassifierProviders(): Promise<{ providers: Array<{id: string; name: string; adapter: string; credentials_present: boolean; input: string}> }> {
  return fetchJson("/classifiers/providers");
}
export function testClassifierNode(config: ClassifierConfig, input: unknown, state: Record<string, unknown>, images: ImageAttachment[] = []): Promise<{route: string | boolean; provider: string; model: string; answers: Record<string, unknown>; trace: AgentChatTrace[]; latencyMs: number}> {
  return fetchJson("/classifiers/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({config, input, state, images}) });
}

export type JevDecisionTemplate = {
  id: string;
  version: number;
  label: string;
  questions: DecisionQuestion[];
  state_mappings: Array<Omit<DecisionStateMapping, "id">>;
  policy_rules: Array<Omit<DecisionPolicyRule, "id"> & { predicates: Array<Omit<DecisionPolicyRule["predicates"][number], "id">> }>;
  default_route: string;
  failure_route: string;
  model: string;
  timeout_seconds: number;
  test_fixtures?: Array<{
    id: string;
    name: string;
    state: Record<string, unknown>;
    expected_route?: string | null;
  }>;
  deprecated?: boolean;
  description?: string;
};

export type JevDecisionRunResult = {
  status: string;
  route: string;
  matched_rule?: string | null;
  resolved_state: Record<string, unknown>;
  answers: Record<string, Record<string, unknown>>;
  warnings: string[];
  error?: string;
  model?: string;
  latency_ms?: number;
};

export type JevDecisionRefineResult = {
  summary?: string;
  questions: DecisionQuestion[];
  state_mappings: Array<Omit<DecisionStateMapping, "id">>;
  policy_rules: Array<Omit<DecisionPolicyRule, "id"> & { predicates: Array<Omit<DecisionPolicyRule["predicates"][number], "id">> }>;
  default_route: string;
  failure_route: string;
};

export function fetchJevDecisionTemplates(): Promise<{ templates: Record<string, JevDecisionTemplate> }> {
  return fetchJson("/jev/decision/templates");
}

export function runJevDecision(config: DecisionCanvasNodeData, state: Record<string, unknown>): Promise<JevDecisionRunResult> {
  const payload = {
    config: {
      name: config.name,
      provider: config.provider,
      template_id: config.templateId,
      template_version: config.templateVersion,
      is_forked: config.isForked,
      state_mappings: config.stateMappings.map(({ id: _id, ...mapping }) => mapping),
      questions: config.questions,
      policy_rules: config.policyRules.map(({ id: ruleId, predicates, ...rule }) => ({ ...rule, id: ruleId, predicates: predicates.map(({ id: predicateId, ...predicate }) => ({ ...predicate, id: predicateId })) })),
      default_route: config.defaultRoute,
      failure_route: config.failureRoute,
      model: config.model,
      timeout_seconds: config.timeoutSeconds,
      test_fixtures: config.testFixtures,
    },
    state,
  };
  return fetchJson("/jev/decision/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function refineJevDecision(
  notes: string,
  current: Pick<DecisionCanvasNodeData, "stateMappings" | "questions" | "policyRules" | "defaultRoute" | "failureRoute" | "routes">,
): Promise<JevDecisionRefineResult> {
  return fetchJson("/jev/decision/refine", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      notes,
      current: {
        state_mappings: current.stateMappings.map(({ id: _id, ...mapping }) => mapping),
        questions: current.questions,
        policy_rules: current.policyRules.map(({ id: ruleId, predicates, ...rule }) => ({ ...rule, id: ruleId, predicates: predicates.map(({ id: predicateId, ...predicate }) => ({ ...predicate, id: predicateId })) })),
        default_route: current.defaultRoute,
        failure_route: current.failureRoute,
        routes: current.routes,
      },
    }),
  });
}

export type ResumeNodeStatus =
  | "skipped"
  | "completed"
  | "resume"
  | "interrupted"
  | "failed"
  | "running"
  | "pending"
  | "waiting";

export type ResumeNodeState = {
  name: string;
  status: ResumeNodeStatus;
  liveCount: number;
  liveDelta: number;
  rerunOnResume: boolean;
  sleepSeconds?: number;
  color: string;
  detail: string;
  lastMessage?: string | null;
};

export type ResumeEvent = {
  id: string;
  author: string;
  invocationId: string;
  nodeName: string | null;
  path: string;
  message?: string | null;
  summary?: string;
  output: unknown;
  errorCode?: string | null;
  errorMessage?: string | null;
  timestamp?: number;
  runtimeStatus?: ResumeNodeStatus;
};

export type ResumeGraph = {
  nodes: Array<{
    id: string;
    type?: string;
    position: { x: number; y: number };
    data: Record<string, unknown>;
    className?: string;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    label?: string;
    type?: string;
    animated?: boolean;
    style?: Record<string, unknown>;
  }>;
};

export type ResumeSessionInfo = {
  service: string;
  dbPath: string;
  uri: string;
  appName: string;
  pipelineNodes: string[];
  nodeSleepSeconds?: Record<string, number>;
  resumable?: boolean;
  graph?: ResumeGraph;
  nodes?: ResumeNodeState[];
};

export type ResumeRunResponse = {
  sessionId: string;
  userId: string;
  invocationId: string | null;
  phase: string;
  isResume?: boolean;
  interrupted: boolean;
  running?: boolean;
  stopAfterNode: string | null;
  resumeNode: string | null;
  interruptedNode: string | null;
  failedNode?: string | null;
  failed?: boolean;
  errorCode?: string | null;
  errorMessage?: string | null;
  runningNode?: string | null;
  skippedNodes: string[];
  liveExecutions: Record<string, number>;
  liveDelta: Record<string, number>;
  liveLog: string[];
  nodes: ResumeNodeState[];
  events: ResumeEvent[];
  graph: ResumeGraph;
  sessionService: ResumeSessionInfo;
  error?: string;
};

export function fetchResumeInfo(): Promise<ResumeSessionInfo> {
  return fetchJson("/resume");
}

export function startResumeRun(body?: {
  session_id?: string;
  message?: string;
  stop_after_node?: string | null;
}): Promise<ResumeRunResponse> {
  return fetchJson("/resume/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
}

export function continueResumeRun(body: {
  session_id: string;
  invocation_id: string;
}): Promise<ResumeRunResponse> {
  return fetchJson("/resume/resume", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function stopResumeRun(sessionId: string): Promise<{ ok: boolean; sessionId: string }> {
  return fetchJson("/resume/stop", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId }),
  });
}

function parseSseChunk(buffer: string): { events: ResumeRunResponse[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const events: ResumeRunResponse[] = [];
  for (const part of parts) {
    const dataLines = part
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart());
    if (!dataLines.length) continue;
    events.push(JSON.parse(dataLines.join("\n")) as ResumeRunResponse);
  }
  return { events, rest };
}

export async function streamResumeRun(
  path: "/resume/stream/start" | "/resume/stream/resume",
  body: Record<string, unknown>,
  onPayload: (payload: ResumeRunResponse) => void,
  signal?: AbortSignal,
): Promise<ResumeRunResponse> {
  const response = await fetch(`${STREAM_API_BASE}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let last: ResumeRunResponse | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSseChunk(buffer);
    buffer = parsed.rest;
    for (const payload of parsed.events) {
      if (payload.error) {
        throw new Error(payload.error);
      }
      last = payload;
      onPayload(payload);
    }
  }

  if (!last) {
    throw new Error("Stream ended without a resume snapshot.");
  }
  return last;
}
