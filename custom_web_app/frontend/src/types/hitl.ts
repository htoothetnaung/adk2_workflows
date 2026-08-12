export type HitlChannel = "chat" | "dashboard";

/** Static definition — comes from the workflow serializer. */
export type HitlNodeData = {
  label: string;
  interruptId: string | "auto";
  responseSchemaName: string | null;
  responseSchema: object | null;
  rerunOnResume: boolean;
  conditional: boolean;
  routes: string[];
  channel: HitlChannel;
  assigneeRole?: string;
  runtime?: HitlRuntimeState;
  /** Wired by the host canvas; demo uses this to flip local mock state. */
  onSubmitResponse?: (interruptId: string, payload: unknown) => void;
} & Record<string, unknown>;

/** Runtime state — driven by SSE later; mocked in the demo. */
export interface HitlRuntimeState {
  status: "idle" | "waiting" | "resolved" | "skipped";
  request?: {
    interruptId: string;
    message?: string;
    payload?: unknown;
    responseSchema?: object | null;
  };
  waitingSince?: string;
  attempt?: number;
  response?: unknown;
  routeTaken?: string;
}
