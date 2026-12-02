import type {
  ExternalIntegrationConfig,
  HitlInterruptMode,
  HitlNodeData,
  HitlResponseType,
  HitlRoute,
  HitlRuntimeState,
  HitlTargetSystem,
  InternalTargetConfig,
} from "./types/hitl";
import type { ClassifierConfig } from "./classifierTypes";

export type ClassifierCanvasNodeData = {
  displayLabel?: string;
  nodeType: "classifier";
  label: string;
  name: string;
  classifierConfig: ClassifierConfig;
  routes: DecisionRoute[];
  score_via_function?: boolean;
  onChange?: (patch: { classifierConfig: ClassifierConfig; routes: DecisionRoute[]; name: string; label: string }) => void;
  onSelect?: () => void;
  onDelete?: () => void;
};

export type FieldInfo = {
  name: string;
  annotation: string;
  required: boolean;
  description?: string;
  default?: unknown;
  default_factory?: string;
};

export type RouterEventTemplate = "route-only" | "route-and-state";

export type RouterRoute = {
  id: string;
  route: string;
  label: string;
  eventTemplate: RouterEventTemplate;
  stateDelta?: Record<string, string>;
};

export type AgentCanvasNodeData = {
  displayLabel?: string;
  nodeType: "agent";
  label: string;
  name: string;
  fieldValues: Record<string, string>;
  onChange?: (patch: Partial<Pick<AgentCanvasNodeData, "name" | "fieldValues">>) => void;
  onDelete?: () => void;
};

export type ActionKind = "function" | "tool" | "jev";

export type ClassifierCallQuestion = {
  name: string;
  type: "Choice" | "Binary" | "Score" | string;
  instructions: string;
  criteria: Record<string, string> | string[] | string;
};

/** Read-only description attached by a backend graph to a FunctionNode that calls BaseClassifier.classify(). */
export type ClassifierCallInfo = {
  method: "BaseClassifier.classify()";
  provider?: string;
  model?: string;
  inputSummary: string;
  outputStateKeys: string[];
  nextStep: string;
  questions: ClassifierCallQuestion[];
};

export type ActionCanvasNodeData = {
  displayLabel?: string;
  nodeType: "action";
  label: string;
  name: string;
  kind: ActionKind;
  description: string;
  /** Callable body or import path when kind is function */
  source: string;
  /** Stable workflow-state key published by this action. */
  outputKey: string;
  /** Visible implementation note for a research tool adapter. */
  systemPrompt: string;
  /** Present only when this FunctionNode calls the typed classifier API. */
  classifierCall?: ClassifierCallInfo;
  simulationMode: "function" | "llm" | "jev_reranker";
  onChange?: (
    patch: Partial<
      Pick<ActionCanvasNodeData, "name" | "kind" | "description" | "source" | "outputKey" | "systemPrompt" | "simulationMode" | "label">
    >,
  ) => void;
  onDelete?: () => void;
};

export type StartCanvasNodeData = {
  nodeType: "start";
  label: string;
  onDelete?: () => void;
};

export type EndCanvasNodeData = {
  nodeType: "end";
  label: string;
  onDelete?: () => void;
};

export type StateValueKind = "string" | "number" | "boolean" | "json";

export type StateEntry = {
  id: string;
  key: string;
  value: string;
  kind: StateValueKind;
};

export type StateSetCanvasNodeData = {
  nodeType: "state_set";
  label: string;
  name: string;
  entries: StateEntry[];
  onChange?: (patch: Partial<Pick<StateSetCanvasNodeData, "name" | "entries" | "label">>) => void;
  onDelete?: () => void;
};

export type RouterCanvasNodeData = {
  nodeType: "router";
  label: string;
  name: string;
  routes: RouterRoute[];
  onChange?: (
    patch: Partial<Pick<RouterCanvasNodeData, "name" | "routes">>,
  ) => void;
  onDelete?: () => void;
};

export type WhileCanvasNodeData = {
  nodeType: "while";
  label: string;
  name: string;
  /** Loop-while expression, e.g. {{state.iteration}} < 5 */
  condition: string;
  maxIterations: number;
  onChange?: (
    patch: Partial<
      Pick<WhileCanvasNodeData, "name" | "condition" | "maxIterations" | "label">
    >,
  ) => void;
  onDelete?: () => void;
};

export type DecisionScenario =
  | "custom"
  | "intent_routing"
  | "input_guardrails"
  | "rag_evidence"
  | "extraction_verification"
  | "tool_response"
  | "answer_validation"
  | "memory_admission"
  | "browser_action"
  | "long_horizon_progress"
  | "long_horizon_result"
  | "long_horizon_memory";

export type DecisionRoute = {
  id: string;
  route: string;
  label: string;
};

export type DecisionQuestionType = "choice" | "noul" | "score";

export type DecisionQuestion = {
  id: string;
  type: DecisionQuestionType;
  instructions: string;
  criteria: Record<string, string> | string[];
  enabled: boolean;
};

export type DecisionStateMapping = {
  id: string;
  alias: string;
  source: string;
  required: boolean;
  source_type?: "workflow_state" | "previous_agent_output" | "previous_action_output" | "user_request";
  node_id?: string | null;
  output_key?: string | null;
  field_path?: string | null;
};

export type DecisionOutputSource = {
  nodeId: string;
  nodeName: string;
  nodeType: "agent" | "action";
  outputKey: string;
  fieldPaths: string[];
};

export type DecisionPredicate = {
  id: string;
  question_id: string;
  metric: "value" | "confidence" | "probability";
  operator: "eq" | "neq" | "gte" | "lte";
  expected: string | number | boolean;
  option?: string;
};

export type DecisionPolicyRule = {
  id: string;
  match: "all" | "any";
  predicates: DecisionPredicate[];
  route: string;
};

export type DecisionFixture = {
  id: string;
  name: string;
  state: Record<string, unknown>;
  expected_route?: string | null;
};

export type DecisionCanvasNodeData = {
  nodeType: "decision";
  label: string;
  name: string;
  provider: "jev";
  templateId: string;
  templateVersion: number;
  isForked: boolean;
  /** Builder's unstructured policy notes used by the server-side refiner. */
  builderNotes: string;
  stateMappings: DecisionStateMapping[];
  questions: DecisionQuestion[];
  policyRules: DecisionPolicyRule[];
  defaultRoute: string;
  failureRoute: string;
  model: string;
  timeoutSeconds: number;
  routes: DecisionRoute[];
  testFixtures: DecisionFixture[];
  onChange?: (
    patch: Partial<
      Pick<
        DecisionCanvasNodeData,
        | "name"
        | "templateId"
        | "templateVersion"
        | "isForked"
        | "builderNotes"
        | "stateMappings"
        | "questions"
        | "policyRules"
        | "defaultRoute"
        | "failureRoute"
        | "model"
        | "timeoutSeconds"
        | "routes"
        | "testFixtures"
        | "label"
      >
    >,
  ) => void;
  onDelete?: () => void;
  /** Opens the node-local configuration drawer without serializing a callback. */
  onSelect?: () => void;
};

export type HitlCanvasNodeData = Omit<HitlNodeData, "routes" | "name"> & {
  nodeType: "hitl";
  label: string;
  name: string;
  message: string;
  payload: string;
  responseType: HitlResponseType;
  responseSchemaName: string | null;
  responseSchema: object | null;
  choiceOptions: string[];
  schemaText: string;
  targetSystem: HitlTargetSystem;
  internalTarget: InternalTargetConfig;
  externalIntegration: ExternalIntegrationConfig;
  interruptMode: HitlInterruptMode;
  interruptId: string | "auto";
  rerunOnResume: boolean;
  conditional: boolean;
  condition: string;
  routes: HitlRoute[];
  runtime?: HitlRuntimeState;
  onChange?: (patch: Partial<HitlCanvasNodeData>) => void;
  onDelete?: () => void;
};

export type CanvasNodeData =
  | StartCanvasNodeData
  | EndCanvasNodeData
  | StateSetCanvasNodeData
  | AgentCanvasNodeData
  | ActionCanvasNodeData
  | RouterCanvasNodeData
  | WhileCanvasNodeData
  | DecisionCanvasNodeData
  | ClassifierCanvasNodeData
  | HitlCanvasNodeData;

export type CanvasEdgeData = {
  route?: string;
  loop?: boolean;
} & Record<string, unknown>;

export type ModelFieldsResponse = Record<string, FieldInfo>;

export const HITL_REQUEST_INPUT_FIELDS: Record<string, FieldInfo> = {
  message: {
    name: "message",
    annotation: "Optional[str]",
    required: false,
    description: "Prompt shown to the human responder.",
  },
  payload: {
    name: "payload",
    annotation: "Optional[Any]",
    required: false,
    description: "Contextual data delivered with the request. Not the response schema.",
  },
  response_schema: {
    name: "response_schema",
    annotation: "Optional[JSONSchema]",
    required: false,
    description: "Expected shape of the human response. Null means Any.",
  },
  interrupt_id: {
    name: "interrupt_id",
    annotation: "str",
    required: false,
    description:
      "ADK correlation ID (function_call.id). Leave auto so ADK generates it at runtime.",
  },
};

export function createRouteId(): string {
  return crypto.randomUUID();
}

export function createDefaultDecisionConfig(name = "decision_1"): Pick<DecisionCanvasNodeData, "name" | "label" | "provider" | "templateId" | "templateVersion" | "isForked" | "builderNotes" | "stateMappings" | "questions" | "policyRules" | "defaultRoute" | "failureRoute" | "model" | "timeoutSeconds" | "routes" | "testFixtures"> {
  // New canvas nodes are deliberately domain-neutral. A bank workflow loaded
  // from the backend can still expose its own routes, but a builder-created
  // node must not silently invent Atenxion specialist ports.
  return {
    name,
    label: name,
    provider: "jev",
    templateId: "custom",
    templateVersion: 1,
    isForked: true,
    builderNotes: "",
    stateMappings: [],
    questions: [{ id: "decision_ready", type: "noul", instructions: "Has the configured decision policy been satisfied by the supplied state?", criteria: { true: "The state clearly satisfies the policy.", false: "The state does not satisfy the policy or evidence is insufficient." }, enabled: true }],
    policyRules: [{ id: "default_review", match: "all", predicates: [{ id: createRouteId(), question_id: "decision_ready", metric: "value", operator: "gte", expected: 0.8 }], route: "review" }],
    defaultRoute: "review",
    failureRoute: "review",
    model: "jev-latest",
    timeoutSeconds: 30,
    routes: [{ id: createRouteId(), route: "review", label: "review" }],
    testFixtures: [],
  };
}

export function createStateEntry(partial?: Partial<StateEntry>): StateEntry {
  return {
    id: crypto.randomUUID(),
    key: partial?.key ?? "",
    value: partial?.value ?? "",
    kind: partial?.kind ?? "string",
  };
}

export function createDefaultRouterRoutes(): RouterRoute[] {
  return [
    {
      id: createRouteId(),
      route: "confirm",
      label: "Confirm",
      eventTemplate: "route-only",
    },
    {
      id: createRouteId(),
      route: "reject",
      label: "Reject",
      eventTemplate: "route-only",
    },
    {
      id: createRouteId(),
      route: "revise",
      label: "Revise",
      eventTemplate: "route-and-state",
      stateDelta: { feedback: "" },
    },
  ];
}
