import {fetchJson, type BackendGraph} from "./client";

export type BrowserVariant = "agent_only" | "llm_verifier" | "openai" | "gemini" | "jev";
export type BrowserConfig = {variant: BrowserVariant; evidence_mode: "text" | "vision"; execution_scope?: "workflow" | "replay"};
export type BrowserCatalog = {scenarios: Array<{id: string; title: string; goal: string; site: string}>;
  variants: Record<BrowserVariant, string>; credentials: Record<string, boolean>; default_config: BrowserConfig};
export type BrowserEvent = {seq: number; type: string; trial_id?: string; variant?: BrowserVariant;
  node?: string; route?: string; observation?: {screenshot: string; url: string; title: string};
  action?: Record<string, unknown>; proposal?: Record<string, unknown>; message?: string;
  status?: string; index?: number; total?: number; trial?: BrowserTrial; call?: Record<string, unknown>};
export type BrowserTrial = {id: string; case_id: string; variant: BrowserVariant; status: string; scope: string;
  grade?: {success: boolean; field_accuracy: number}; fields?: Array<{name: string; value: string}>;
  error?: string; latency_ms?: number; browser_ms?: number; estimated_usd?: number | null;
  calls?: Array<Record<string, unknown>>; route?: string; gold_route?: string;
  source_run?: string; source_trial?: string; screenshot?: string; evidence?: {observation?: {title: string; url: string}; proposed_answer?: unknown}};
export type BrowserRun = {id: string; status: string; config: Record<string, unknown>; trials: BrowserTrial[];
  report?: {summary: Array<Record<string, unknown>>; recorded_trials: number; calls: number; accounted_budget_usd: number}};
export type StandupDraft = {provider: "openai" | "gemini" | "jev"; tasks: string[]; notes?: string | null; blockers?: string | null;
  linked_item?: string; provider_consent: boolean};
export type StandupDraftResult = {session_id: string; status: string; route?: string | null;
  answer_key?: Record<string, unknown> | null; proposed_fields: Record<string, unknown>;
  observed_form_fields: Array<Record<string, string>>;
  screenshot_data_url?: string | null; events: BrowserEvent[]; message: string; expires_in_seconds: number};
export const browserBase = `${import.meta.env.VITE_API_BASE ?? "/api"}/browser-benchmark`;
export function browserCatalog() {return fetchJson<BrowserCatalog>("/browser-benchmark/catalog");}
export function browserGraph(config: BrowserConfig) {return fetchJson<BackendGraph>("/browser-benchmark/graph", {
  method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(config)});}
export function browserRun(id: string) {return fetchJson<BrowserRun>(`/browser-benchmark/runs/${id}`);}
export function browserStart(body: Record<string, unknown>) {return fetchJson<{id: string}>("/browser-benchmark/runs", {
  method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});}
export function browserCancel(id: string) {return fetchJson(`/browser-benchmark/runs/${id}/cancel`, {method: "POST"});}
export function browserRecent() {return fetchJson<Array<{id: string; status: string}>>("/browser-benchmark/runs");}
export function standupDraftStatus() {return fetchJson<{credentials_ready: boolean; provider_keys: Record<string, boolean>}>("/browser-benchmark/standup-draft/status");}
export function standupDraftGraph(variant: StandupDraft["provider"]) {return fetchJson<BackendGraph>("/browser-benchmark/standup-draft/graph", {
  method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({variant})});}
export function startStandupDraft(body: StandupDraft) {return fetchJson<StandupDraftResult>("/browser-benchmark/standup-draft", {
  method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});}
export function confirmStandupDraftSave(sessionId: string) {return fetchJson<{status: string; message: string}>(`/browser-benchmark/standup-draft/${sessionId}/confirm-save`, {method: "POST"});}
export function discardStandupDraft(sessionId: string) {return fetchJson<{status: string; message: string}>(`/browser-benchmark/standup-draft/${sessionId}`, {method: "DELETE"});}
