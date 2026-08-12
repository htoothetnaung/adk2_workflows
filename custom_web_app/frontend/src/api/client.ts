import type { ModelFieldsResponse } from "../types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`);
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
