import type {
  ExternalAuthType,
  ExternalExpirationPreset,
  ExternalHttpMethod,
  ExternalIntegrationConfig,
} from "../types/hitl";
import {
  AUTH_TYPE_LABELS,
  EXPIRATION_PRESET_LABELS,
  authRequiresCredential,
  createHeaderEntry,
  expiresFromPreset,
  isProtectedHeaderName,
} from "./hitl/hitlConfig";

type HitlExternalIntegrationFieldsProps = {
  value: ExternalIntegrationConfig;
  onChange: (next: ExternalIntegrationConfig) => void;
};

const AUTH_TYPES = Object.keys(AUTH_TYPE_LABELS) as ExternalAuthType[];
const EXPIRATION_PRESETS = Object.keys(
  EXPIRATION_PRESET_LABELS,
) as ExternalExpirationPreset[];

export function HitlExternalIntegrationFields({
  value,
  onChange,
}: HitlExternalIntegrationFieldsProps) {
  const patch = (next: Partial<ExternalIntegrationConfig>) => {
    onChange({ ...value, ...next });
  };

  const addHeader = () => {
    patch({ headers: [...value.headers, createHeaderEntry()] });
  };

  const updateHeader = (id: string, key: string, headerValue: string) => {
    patch({
      headers: value.headers.map((header) =>
        header.id === id ? { ...header, key, value: headerValue } : header,
      ),
    });
  };

  const removeHeader = (id: string) => {
    patch({ headers: value.headers.filter((header) => header.id !== id) });
  };

  return (
    <section className="router-panel__section">
      <h3>External Integration</h3>
      <p className="router-panel__hint">
        Integration metadata for a future adapter. The builder does not send HTTP
        requests or store secrets.
      </p>

      <label className="router-panel__field">
        <span>Integration Name</span>
        <input
          value={value.name}
          onChange={(event) => patch({ name: event.target.value })}
          placeholder="Finance Approval API"
        />
      </label>

      <label className="router-panel__field">
        <span>Endpoint URL</span>
        <input
          value={value.endpointUrl}
          onChange={(event) => patch({ endpointUrl: event.target.value })}
          placeholder="https://example.internal/api/hitl/request"
        />
      </label>

      <label className="router-panel__field">
        <span>HTTP Method</span>
        <select
          value={value.httpMethod}
          onChange={(event) =>
            patch({ httpMethod: event.target.value as ExternalHttpMethod })
          }
        >
          <option value="POST">POST</option>
          <option value="PUT">PUT</option>
        </select>
      </label>

      <h3>Authentication</h3>
      <label className="router-panel__field">
        <span>Auth Type</span>
        <select
          value={value.auth.type}
          onChange={(event) => {
            const type = event.target.value as ExternalAuthType;
            patch({
              auth: {
                type,
                credentialRef: type === "none" ? undefined : value.auth.credentialRef,
                apiKeyLocation: type === "api_key" ? value.auth.apiKeyLocation ?? "header" : undefined,
                apiKeyName: type === "api_key" ? value.auth.apiKeyName ?? "X-API-Key" : undefined,
              },
            });
          }}
        >
          {AUTH_TYPES.map((type) => (
            <option key={type} value={type}>
              {AUTH_TYPE_LABELS[type]}
            </option>
          ))}
        </select>
      </label>

      {authRequiresCredential(value.auth.type) ? (
        <label className="router-panel__field">
          <span>Credential Reference</span>
          <input
            value={value.auth.credentialRef ?? ""}
            onChange={(event) =>
              patch({
                auth: { ...value.auth, credentialRef: event.target.value },
              })
            }
            placeholder="cred_finance_api"
          />
        </label>
      ) : null}

      {value.auth.type === "api_key" ? (
        <>
          <label className="router-panel__field">
            <span>API Key Location</span>
            <select
              value={value.auth.apiKeyLocation ?? "header"}
              onChange={(event) =>
                patch({
                  auth: {
                    ...value.auth,
                    apiKeyLocation: event.target.value as "header" | "query",
                  },
                })
              }
            >
              <option value="header">Header</option>
              <option value="query">Query Parameter</option>
            </select>
          </label>
          <label className="router-panel__field">
            <span>API Key Name</span>
            <input
              value={value.auth.apiKeyName ?? ""}
              onChange={(event) =>
                patch({
                  auth: { ...value.auth, apiKeyName: event.target.value },
                })
              }
              placeholder="X-API-Key"
            />
          </label>
        </>
      ) : null}

      <h3>Request</h3>
      <div className="router-panel__section-header">
        <h3>Headers</h3>
        <button type="button" className="router-panel__add" onClick={addHeader}>
          + Add header
        </button>
      </div>
      <p className="router-panel__hint">
        Do not set Authorization, Host, or Content-Length — those are runtime-managed.
      </p>
      {value.headers.map((header) => (
        <article key={header.id} className="router-panel__route-card">
          <div className="router-panel__route-header">
            <strong>{header.key || "Header"}</strong>
            <button
              type="button"
              className="router-panel__remove"
              onClick={() => removeHeader(header.id)}
            >
              Remove
            </button>
          </div>
          <label className="router-panel__field">
            <span>Key</span>
            <input
              value={header.key}
              onChange={(event) =>
                updateHeader(header.id, event.target.value, header.value)
              }
              placeholder="X-Tenant-ID"
            />
          </label>
          {isProtectedHeaderName(header.key) ? (
            <p className="router-panel__hint hitl-panel__hint">
              This header is runtime-managed and should not be configured here.
            </p>
          ) : null}
          <label className="router-panel__field">
            <span>Value</span>
            <input
              value={header.value}
              onChange={(event) =>
                updateHeader(header.id, header.key, event.target.value)
              }
              placeholder="finance"
            />
          </label>
        </article>
      ))}

      <label className="router-panel__field">
        <span>Request Mapping</span>
        <textarea
          rows={8}
          value={value.requestMappingText}
          onChange={(event) => patch({ requestMappingText: event.target.value })}
          placeholder='{"requestId": "{{interrupt_id}}", "question": "{{message}}"}'
        />
      </label>
      <p className="router-panel__hint">
        Template only. Variables such as <code>interrupt_id</code>,{" "}
        <code>message</code>, and <code>payload</code> are not evaluated in the builder.
      </p>

      <label className="router-panel__field">
        <span>Metadata</span>
        <textarea
          rows={4}
          value={value.metadataText}
          onChange={(event) => patch({ metadataText: event.target.value })}
          placeholder='{"team": "finance", "priority": "high"}'
        />
      </label>
      <p className="router-panel__hint">
        Routing metadata. Separate from the RequestInput payload.
      </p>

      <h3>Response</h3>
      <label className="router-panel__field">
        <span>Response Mode</span>
        <input value="Webhook / Callback" readOnly />
      </label>
      <label className="router-panel__field">
        <span>Callback URL</span>
        <input value="Available when runtime integration is enabled" readOnly />
      </label>
      <p className="router-panel__hint">
        Do not point this at ADK&apos;s internal resume endpoint.
      </p>

      <label className="router-panel__field">
        <span>Expiration</span>
        <select
          value={value.expirationPreset}
          onChange={(event) => {
            const expirationPreset = event.target.value as ExternalExpirationPreset;
            patch({
              expirationPreset,
              expiresInSeconds: expiresFromPreset(
                expirationPreset,
                value.expiresInSeconds,
              ),
            });
          }}
        >
          {EXPIRATION_PRESETS.map((preset) => (
            <option key={preset} value={preset}>
              {EXPIRATION_PRESET_LABELS[preset]}
            </option>
          ))}
        </select>
      </label>
      {value.expirationPreset === "custom" ? (
        <label className="router-panel__field">
          <span>Expires in seconds</span>
          <input
            type="number"
            min={1}
            value={value.expiresInSeconds ?? ""}
            onChange={(event) => {
              const next = Number.parseInt(event.target.value, 10);
              patch({
                expiresInSeconds: Number.isFinite(next) ? next : undefined,
              });
            }}
          />
        </label>
      ) : null}

      <details className="hitl-panel__advanced">
        <summary>Advanced</summary>
        <label className="router-panel__field">
          <span>Delivery Timeout (seconds)</span>
          <input
            type="number"
            min={1}
            value={value.advanced.deliveryTimeoutSeconds ?? ""}
            onChange={(event) => {
              const next = Number.parseInt(event.target.value, 10);
              patch({
                advanced: {
                  ...value.advanced,
                  deliveryTimeoutSeconds: Number.isFinite(next) ? next : undefined,
                },
              });
            }}
          />
        </label>
        <label className="router-panel__field hitl-panel__checkbox">
          <input
            type="checkbox"
            checked={value.advanced.retryEnabled}
            onChange={(event) =>
              patch({
                advanced: {
                  ...value.advanced,
                  retryEnabled: event.target.checked,
                },
              })
            }
          />
          <span>Retry Failed Delivery</span>
        </label>
        {value.advanced.retryEnabled ? (
          <>
            <label className="router-panel__field">
              <span>Maximum Attempts</span>
              <input
                type="number"
                min={1}
                value={value.advanced.maxAttempts}
                onChange={(event) => {
                  const next = Number.parseInt(event.target.value, 10);
                  patch({
                    advanced: {
                      ...value.advanced,
                      maxAttempts: Number.isFinite(next) && next > 0 ? next : 1,
                    },
                  });
                }}
              />
            </label>
            <label className="router-panel__field">
              <span>Retry Delay (seconds)</span>
              <input
                type="number"
                min={0}
                value={value.advanced.retryDelaySeconds}
                onChange={(event) => {
                  const next = Number.parseInt(event.target.value, 10);
                  patch({
                    advanced: {
                      ...value.advanced,
                      retryDelaySeconds: Number.isFinite(next) && next >= 0 ? next : 0,
                    },
                  });
                }}
              />
            </label>
          </>
        ) : null}
      </details>
    </section>
  );
}
