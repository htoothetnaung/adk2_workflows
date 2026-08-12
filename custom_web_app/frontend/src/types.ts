import type { HitlNodeData } from "./types/hitl";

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
  nodeType: "agent";
  label: string;
  name: string;
  fieldValues: Record<string, string>;
  onChange?: (patch: Partial<Pick<AgentCanvasNodeData, "name" | "fieldValues">>) => void;
  onDelete?: () => void;
};

export type ActionKind = "function" | "tool";

export type ActionCanvasNodeData = {
  nodeType: "action";
  label: string;
  name: string;
  kind: ActionKind;
  description: string;
  /** Callable body or import path when kind is function */
  source: string;
  onChange?: (
    patch: Partial<
      Pick<ActionCanvasNodeData, "name" | "kind" | "description" | "source" | "label">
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

export type HitlCanvasNodeData = HitlNodeData & {
  nodeType: "hitl";
  fieldValues: Record<string, string>;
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
  | HitlCanvasNodeData;

export type CanvasEdgeData = {
  route?: string;
} & Record<string, unknown>;

export type ModelFieldsResponse = Record<string, FieldInfo>;

export const HITL_REQUEST_INPUT_FIELDS: Record<string, FieldInfo> = {
  interrupt_id: {
    name: "interrupt_id",
    annotation: "str",
    required: false,
    description: "Correlation ID for the pause (can be auto-generated).",
  },
  payload: {
    name: "payload",
    annotation: "Optional[Any]",
    required: false,
    description: "Arbitrary context object delivered with the request.",
  },
  message: {
    name: "message",
    annotation: "Optional[str]",
    required: false,
    description: "Prompt shown to the human responder.",
  },
  response_schema: {
    name: "response_schema",
    annotation: "Optional[JSONSchema]",
    required: false,
    description: "Expected shape of the human response. Null means free text.",
  },
};

export function createRouteId(): string {
  return crypto.randomUUID();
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
