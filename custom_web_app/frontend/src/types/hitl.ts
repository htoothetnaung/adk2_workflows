export type HitlChannel = "chat" | "dashboard";

export type HitlTargetSystem = "internal" | "external";

/** Extensible later with team | role | group without replacing this model. */
export type InternalRecipientType = "user";

export type InternalTargetConfig = {
  recipientType: InternalRecipientType;
  userRef: string;
  displayName?: string;
  email?: string;
};

export type ExternalAuthType =
  | "none"
  | "api_key"
  | "bearer"
  | "basic"
  | "oauth2"
  | "custom";

export type ExternalApiKeyLocation = "header" | "query";

export type ExternalHttpMethod = "POST" | "PUT";

export type HitlHeaderEntry = {
  id: string;
  key: string;
  value: string;
};

export type ExternalAuthConfig = {
  type: ExternalAuthType;
  credentialRef?: string;
  apiKeyLocation?: ExternalApiKeyLocation;
  apiKeyName?: string;
};

export type ExternalExpirationPreset =
  | "none"
  | "1800"
  | "3600"
  | "14400"
  | "86400"
  | "custom";

export type ExternalAdvancedConfig = {
  deliveryTimeoutSeconds?: number;
  retryEnabled: boolean;
  maxAttempts: number;
  retryDelaySeconds: number;
};

export type ExternalIntegrationConfig = {
  name: string;
  endpointUrl: string;
  httpMethod: ExternalHttpMethod;
  auth: ExternalAuthConfig;
  headers: HitlHeaderEntry[];
  /** JSON text describing how the normalized HITL request is mapped. Not evaluated here. */
  requestMappingText: string;
  /** Integration routing metadata JSON. Separate from RequestInput payload. */
  metadataText: string;
  responseMode: "webhook";
  expirationPreset: ExternalExpirationPreset;
  expiresInSeconds?: number;
  advanced: ExternalAdvancedConfig;
};

export type HitlInterruptMode = "auto" | "custom";

export type HitlResponseType =
  | "text"
  | "number"
  | "boolean"
  | "choice"
  | "multiple_choice"
  | "object"
  | "custom";

export type HitlRoute = {
  id: string;
  route: string;
  label: string;
};

/** ADK function-call name for RequestInput events. Runtime only. */
export const ADK_REQUEST_INPUT_FUNCTION_NAME = "adk_request_input";

/**
 * Integration-level request the eventual runtime adapter should emit.
 * `interrupt_id` is ADK `function_call.id`, never the React Flow node id.
 * `target_system` is builder/integration metadata, not a RequestInput field.
 */
export type HumanInputRequest = {
  type: "human_input_request";
  interrupt_id: string;
  message: string;
  payload: unknown;
  response_schema: object | null;
  target_system: HitlTargetSystem;
};

/** Static definition shared by the builder and the mock HITL demo. */
export type HitlNodeData = {
  label: string;
  name?: string;
  message?: string;
  payload?: string;
  responseType?: HitlResponseType;
  responseSchemaName: string | null;
  responseSchema: object | null;
  choiceOptions?: string[];
  schemaText?: string;
  targetSystem?: HitlTargetSystem;
  internalTarget?: InternalTargetConfig;
  externalIntegration?: ExternalIntegrationConfig;
  interruptMode?: HitlInterruptMode;
  interruptId: string | "auto";
  /** Always true for builder HITL nodes (`@node(rerun_on_resume=True)`). */
  rerunOnResume: boolean;
  conditional: boolean;
  condition?: string;
  routes: HitlRoute[] | string[];
  /** Demo-only mock delivery. Not an ADK RequestInput field. */
  channel?: HitlChannel;
  assigneeRole?: string;
  runtime?: HitlRuntimeState;
  onDelete?: () => void;
  onSubmitResponse?: (interruptId: string, payload: unknown) => void;
};

/** Runtime overlay — visual/mock in the builder and HITL demo; not executed here. */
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
