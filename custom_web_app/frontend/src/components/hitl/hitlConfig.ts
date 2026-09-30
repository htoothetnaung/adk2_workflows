import type {
  ExternalAuthType,
  ExternalExpirationPreset,
  ExternalIntegrationConfig,
  HitlHeaderEntry,
  HitlInterruptMode,
  HitlNodeData,
  HitlResponseType,
  HitlRoute,
  HitlTargetSystem,
  HumanInputRequest,
  InternalTargetConfig,
} from "../../types/hitl";
import { ADK_REQUEST_INPUT_FUNCTION_NAME } from "../../types/hitl";

export const HITL_RESPONSE_TYPE_LABELS: Record<HitlResponseType, string> = {
  text: "Text",
  number: "Number",
  boolean: "Boolean",
  choice: "Choice",
  multiple_choice: "Multiple Choice",
  object: "Structured Object",
  custom: "Custom JSON Schema",
};

export const DEFAULT_OBJECT_SCHEMA = {
  type: "object",
  properties: {
    name: { type: "string" },
    age: { type: "number" },
  },
  required: ["name"],
};

export const TEXT_RESPONSE_SCHEMA = { type: "string" };

export const DEFAULT_REQUEST_MAPPING = {
  requestId: "{{interrupt_id}}",
  question: "{{message}}",
  context: "{{payload}}",
  schema: "{{response_schema}}",
};

export const PROTECTED_HEADER_NAMES = new Set([
  "authorization",
  "host",
  "content-length",
]);

export const AUTH_TYPE_LABELS: Record<ExternalAuthType, string> = {
  none: "None",
  api_key: "API Key",
  bearer: "Bearer Token",
  basic: "Basic Auth",
  oauth2: "OAuth 2.0",
  custom: "Custom Credential",
};

export const EXPIRATION_PRESET_LABELS: Record<ExternalExpirationPreset, string> = {
  none: "No expiration",
  "1800": "30 minutes",
  "3600": "1 hour",
  "14400": "4 hours",
  "86400": "1 day",
  custom: "Custom",
};

export function createDefaultInternalTarget(): InternalTargetConfig {
  return {
    recipientType: "user",
    userRef: "",
  };
}

export function createDefaultExternalIntegration(): ExternalIntegrationConfig {
  return {
    name: "",
    endpointUrl: "",
    httpMethod: "POST",
    auth: { type: "none" },
    headers: [],
    requestMappingText: JSON.stringify(DEFAULT_REQUEST_MAPPING, null, 2),
    metadataText: "",
    responseMode: "webhook",
    expirationPreset: "none",
    advanced: {
      deliveryTimeoutSeconds: 30,
      retryEnabled: false,
      maxAttempts: 3,
      retryDelaySeconds: 5,
    },
  };
}

export function createHeaderEntry(
  partial?: Partial<HitlHeaderEntry>,
): HitlHeaderEntry {
  return {
    id: partial?.id ?? crypto.randomUUID(),
    key: partial?.key ?? "",
    value: partial?.value ?? "",
  };
}

export function isProtectedHeaderName(key: string): boolean {
  return PROTECTED_HEADER_NAMES.has(key.trim().toLowerCase());
}

export function isValidHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function authRequiresCredential(type: ExternalAuthType): boolean {
  return type !== "none";
}

export function expiresFromPreset(
  preset: ExternalExpirationPreset,
  customSeconds?: number,
): number | undefined {
  if (preset === "none") return undefined;
  if (preset === "custom") {
    return customSeconds && customSeconds > 0 ? customSeconds : undefined;
  }
  return Number.parseInt(preset, 10);
}

export function createHitlRoute(
  partial?: Partial<HitlRoute>,
): HitlRoute {
  const route = partial?.route ?? `route_${crypto.randomUUID().slice(0, 4)}`;
  return {
    id: partial?.id ?? crypto.randomUUID(),
    route,
    label: partial?.label ?? route,
  };
}

export function normalizeHitlRoutes(routes: HitlNodeData["routes"] | undefined): HitlRoute[] {
  if (!Array.isArray(routes)) return [];
  const normalized: HitlRoute[] = [];
  for (const entry of routes) {
    if (typeof entry === "string") {
      const route = entry.trim();
      if (!route) continue;
      normalized.push({ id: route, route, label: route });
      continue;
    }
    if (!entry || typeof entry !== "object") continue;
    const route = String(entry.route ?? "").trim();
    const id = String(entry.id ?? route).trim();
    if (!id && !route) continue;
    normalized.push({
      id: id || route,
      route: route || id,
      label: entry.label?.trim() || route || id,
    });
  }
  return normalized;
}

export function resolveHitlTargetSystem(data: HitlNodeData): HitlTargetSystem {
  if (data.targetSystem === "internal" || data.targetSystem === "external") {
    return data.targetSystem;
  }
  return "internal";
}

export function resolveHitlInterruptMode(data: HitlNodeData): HitlInterruptMode {
  if (data.interruptMode === "auto" || data.interruptMode === "custom") {
    return data.interruptMode;
  }
  return !data.interruptId || data.interruptId === "auto" ? "auto" : "custom";
}

export function resolveHitlResponseType(data: HitlNodeData): HitlResponseType {
  if (data.responseType) return data.responseType;
  const schema = data.responseSchema;
  if (!schema || typeof schema !== "object") return "text";
  const typed = schema as { type?: string; enum?: unknown[]; items?: { enum?: unknown[] } };
  if (typed.type === "boolean") return "boolean";
  if (typed.type === "number" || typed.type === "integer") return "number";
  if (typed.type === "array") return "multiple_choice";
  if (typed.type === "object") return "object";
  if (typed.type === "string" && Array.isArray(typed.enum)) return "choice";
  if (typed.type === "string") return "text";
  return "custom";
}

export function tryParseJson(raw: string): { value: unknown; error: boolean } {
  const trimmed = raw.trim();
  if (!trimmed) return { value: undefined, error: false };
  try {
    return { value: JSON.parse(trimmed), error: false };
  } catch {
    return { value: undefined, error: true };
  }
}

export function buildHitlResponseSchema(
  type: HitlResponseType,
  choiceOptions: string[],
  schemaText: string,
): { schema: object | null; name: string | null } {
  const options = choiceOptions.map((option) => option.trim()).filter(Boolean);

  switch (type) {
    case "text":
      return { schema: { type: "string" }, name: "Text" };
    case "number":
      return { schema: { type: "number" }, name: "Number" };
    case "boolean":
      return { schema: { type: "boolean" }, name: "Boolean" };
    case "choice":
      return {
        schema: { type: "string", enum: options },
        name: "Choice",
      };
    case "multiple_choice":
      return {
        schema: {
          type: "array",
          items: { type: "string", enum: options },
        },
        name: "MultipleChoice",
      };
    case "object":
    case "custom": {
      const parsed = tryParseJson(schemaText);
      if (parsed.error || parsed.value === undefined) {
        if (type === "object") {
          return { schema: DEFAULT_OBJECT_SCHEMA, name: "StructuredObject" };
        }
        return { schema: null, name: null };
      }
      if (!parsed.value || typeof parsed.value !== "object" || Array.isArray(parsed.value)) {
        return { schema: null, name: type === "object" ? "StructuredObject" : "CustomSchema" };
      }
      const record = parsed.value as { title?: unknown };
      const title =
        typeof record.title === "string"
          ? record.title
          : type === "object"
            ? "StructuredObject"
            : "CustomSchema";
      return { schema: parsed.value, name: title };
    }
  }
}

export function parsePayloadValue(raw: string): unknown {
  const parsed = tryParseJson(raw);
  if (parsed.error || parsed.value === undefined) return undefined;
  return parsed.value;
}

export function formatRequestInputPreview(data: {
  interruptMode: HitlInterruptMode;
  interruptId: string | "auto";
  message: string;
  payload: string;
  responseSchema: object | null;
  responseSchemaName: string | null;
}): string {
  const interrupt =
    data.interruptMode === "custom" && data.interruptId && data.interruptId !== "auto"
      ? `interrupt_id="${data.interruptId}"`
      : "interrupt_id=<auto>";
  const parts = [interrupt];
  if (data.message.trim()) {
    const clipped =
      data.message.length > 48 ? `${data.message.slice(0, 48)}…` : data.message;
    parts.push(`message=${JSON.stringify(clipped)}`);
  }
  const payload = parsePayloadValue(data.payload);
  if (payload !== undefined) {
    parts.push("payload=…");
  }
  if (data.responseSchema) {
    parts.push(`response_schema=${data.responseSchemaName ?? "schema"}`);
  }
  return `RequestInput(${parts.join(", ")})`;
}

export function formatHumanInputContractPreview(data: {
  interruptMode: HitlInterruptMode;
  interruptId: string | "auto";
  message: string;
  payload: string;
  responseSchema: object | null;
  targetSystem: HitlTargetSystem;
}): HumanInputRequest {
  const customId =
    data.interruptMode === "custom" && data.interruptId && data.interruptId !== "auto"
      ? data.interruptId
      : "<ADK function_call.id>";
  const payload = parsePayloadValue(data.payload);
  return {
    type: "human_input_request",
    interrupt_id: customId,
    message: data.message,
    payload: payload === undefined ? {} : payload,
    response_schema: data.responseSchema,
    target_system: data.targetSystem,
  };
}

export function hitlConfigHints(data: {
  message: string;
  responseType: HitlResponseType;
  choiceOptions: string[];
  schemaText: string;
  payload: string;
  routes: HitlRoute[];
  targetSystem: HitlTargetSystem;
  internalTarget?: InternalTargetConfig;
  externalIntegration?: ExternalIntegrationConfig;
  interruptMode: HitlInterruptMode;
  interruptId: string | "auto";
  conditional: boolean;
  condition: string;
}): string[] {
  const hints: string[] = [];

  if (!data.message.trim()) {
    hints.push("Message is empty. ADK allows this; the human prompt will be blank.");
  }

  if (
    (data.responseType === "choice" || data.responseType === "multiple_choice") &&
    data.choiceOptions.map((option) => option.trim()).filter(Boolean).length === 0
  ) {
    hints.push("Add at least one option for this response type.");
  }

  if (data.responseType === "object" || data.responseType === "custom") {
    const parsed = tryParseJson(data.schemaText);
    if (data.schemaText.trim() && parsed.error) {
      hints.push("Response schema is not valid JSON.");
    } else if (
      data.responseType === "object" &&
      parsed.value &&
      typeof parsed.value === "object" &&
      !Array.isArray(parsed.value) &&
      (parsed.value as { type?: string }).type !== "object"
    ) {
      hints.push("Structured object schema should use type: object.");
    }
  }

  if (data.payload.trim()) {
    const parsed = tryParseJson(data.payload);
    if (parsed.error) hints.push("Payload is not valid JSON.");
  }

  const routeValues = data.routes.map((route) => route.route.trim()).filter(Boolean);
  if (new Set(routeValues).size !== routeValues.length) {
    hints.push("Route values should be unique.");
  }

  if (data.targetSystem !== "internal" && data.targetSystem !== "external") {
    hints.push("Target system must be Internal or External.");
  }

  if (data.targetSystem === "internal") {
    const recipient = data.internalTarget;
    if (!recipient || recipient.recipientType !== "user" || !recipient.userRef.trim()) {
      hints.push("Select the internal user who should receive this request.");
    }
  }

  if (data.targetSystem === "external") {
    const integration = data.externalIntegration;
    if (!integration || !integration.name.trim()) {
      hints.push("Integration name is required for an external target.");
    }
    if (!integration?.endpointUrl.trim()) {
      hints.push("Endpoint URL is required for an external target.");
    } else if (!isValidHttpUrl(integration.endpointUrl.trim())) {
      hints.push("Endpoint URL must be a valid http:// or https:// URL.");
    }
    if (integration && integration.httpMethod !== "POST" && integration.httpMethod !== "PUT") {
      hints.push("HTTP method must be POST or PUT.");
    }
    if (integration && authRequiresCredential(integration.auth.type)) {
      if (!integration.auth.credentialRef?.trim()) {
        hints.push("Credential reference is required for this auth type. Do not store the secret here.");
      }
    }
    if (integration?.auth.type === "api_key" && !integration.auth.apiKeyName?.trim()) {
      hints.push("API key name is required (for example X-API-Key).");
    }
    if (integration?.requestMappingText.trim()) {
      const parsed = tryParseJson(integration.requestMappingText);
      if (parsed.error) hints.push("Request mapping is not valid JSON.");
    }
    if (integration?.metadataText.trim()) {
      const parsed = tryParseJson(integration.metadataText);
      if (parsed.error) hints.push("Metadata is not valid JSON.");
      else if (parsed.value && (typeof parsed.value !== "object" || Array.isArray(parsed.value))) {
        hints.push("Metadata should be a JSON object.");
      }
    }
    if (integration?.expirationPreset === "custom") {
      const seconds = integration.expiresInSeconds;
      if (seconds == null || !Number.isFinite(seconds) || seconds <= 0) {
        hints.push("Custom expiration must be a positive number of seconds.");
      }
    }
    if (integration?.advanced.retryEnabled) {
      if (!Number.isFinite(integration.advanced.maxAttempts) || integration.advanced.maxAttempts < 1) {
        hints.push("Maximum attempts must be at least 1.");
      }
      if (
        !Number.isFinite(integration.advanced.retryDelaySeconds) ||
        integration.advanced.retryDelaySeconds < 0
      ) {
        hints.push("Retry delay must be 0 or greater.");
      }
    }
    const protectedUsed = (integration?.headers ?? []).some((header) =>
      isProtectedHeaderName(header.key),
    );
    if (protectedUsed) {
      hints.push("Authorization, Host, and Content-Length are runtime-managed and should not be set here.");
    }
  }

  if (
    data.interruptMode === "custom" &&
    (!data.interruptId || data.interruptId === "auto" || !String(data.interruptId).trim())
  ) {
    hints.push("Custom interrupt ID is empty. ADK will generate function_call.id at runtime.");
  }

  if (data.conditional && !data.condition.trim()) {
    hints.push("Conditional is on but the expression is empty.");
  }

  return hints;
}

export { ADK_REQUEST_INPUT_FUNCTION_NAME };
