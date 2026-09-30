import type { ModelFieldsResponse } from "../types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";
const STREAM_API_BASE =
  import.meta.env.VITE_STREAM_API_BASE ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000/api" : API_BASE);

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function fetchAgentFields(): Promise<ModelFieldsResponse> {
  return fetchJson<ModelFieldsResponse>("/adk-models/fields/agent");
}

export function fetchEventFields(): Promise<ModelFieldsResponse> {
  return fetchJson<ModelFieldsResponse>("/adk-models/fields/event");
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
