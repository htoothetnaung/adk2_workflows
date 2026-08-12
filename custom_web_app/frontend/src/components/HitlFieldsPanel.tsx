import { HITL_REQUEST_INPUT_FIELDS, type HitlCanvasNodeData } from "../types";
import type { HitlChannel } from "../types/hitl";

type HitlFieldsPanelProps = {
  node: HitlCanvasNodeData;
  onChange: (patch: Partial<HitlCanvasNodeData>) => void;
  onClose: () => void;
};

function shortenAnnotation(annotation: string): string {
  return annotation
    .replaceAll("typing.", "")
    .replaceAll("google.adk.", "")
    .replaceAll("google.genai.types.", "genai.");
}

function formatRequestInputPreview(node: HitlCanvasNodeData): string {
  const interruptId =
    node.interruptId === "auto"
      ? "<auto>"
      : `"${node.fieldValues.interrupt_id || node.interruptId}"`;
  const parts = [`interrupt_id=${interruptId}`];

  const message = node.fieldValues.message?.trim();
  if (message) parts.push(`message="${message}"`);

  const payload = node.fieldValues.payload?.trim();
  if (payload) parts.push(`payload=${payload}`);

  if (node.responseSchemaName) {
    parts.push(`response_schema=${node.responseSchemaName}`);
  }

  return `RequestInput(${parts.join(", ")})`;
}

function parseResponseSchema(
  raw: string,
): { responseSchema: object | null; responseSchemaName: string | null } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { responseSchema: null, responseSchemaName: null };
  }

  try {
    const parsed = JSON.parse(trimmed) as { title?: string };
    return {
      responseSchema: parsed,
      responseSchemaName:
        typeof parsed.title === "string" ? parsed.title : "CustomSchema",
    };
  } catch {
    return {
      responseSchema: null,
      responseSchemaName: null,
    };
  }
}

function parseRoutes(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((route) => route.trim())
    .filter(Boolean);
}

export function HitlFieldsPanel({
  node,
  onChange,
  onClose,
}: HitlFieldsPanelProps) {
  const requestFieldEntries = Object.entries(HITL_REQUEST_INPUT_FIELDS);
  const routesText = node.routes.join("\n");

  const updateFieldValue = (fieldName: string, value: string) => {
    const nextValues = { ...node.fieldValues, [fieldName]: value };
    const patch: Partial<HitlCanvasNodeData> = { fieldValues: nextValues };

    if (fieldName === "interrupt_id") {
      const trimmed = value.trim();
      patch.interruptId = !trimmed || trimmed === "auto" ? "auto" : trimmed;
    }

    if (fieldName === "response_schema") {
      Object.assign(patch, parseResponseSchema(value));
    }

    onChange(patch);
  };

  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="Human input configuration">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">Human input</p>
            <h2>{node.label}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose}>
            ×
          </button>
        </header>

        <div className="fields-panel__body">
          <section className="router-panel__section">
            <label className="router-panel__field">
              <span>Label</span>
              <input
                value={node.label}
                onChange={(event) => onChange({ label: event.target.value })}
                placeholder="manager_approval"
              />
            </label>
          </section>

          <section className="router-panel__section">
            <h3>RequestInput fields</h3>
            <p className="router-panel__hint">
              Configure the ADK pause event emitted by this gate.
            </p>

            {requestFieldEntries.map(([fieldName, field]) => (
              <section key={fieldName} className="fields-panel__field">
                <div className="fields-panel__field-meta">
                  <strong>{fieldName}</strong>
                  {field.required ? (
                    <span className="fields-panel__badge fields-panel__badge--required">
                      required
                    </span>
                  ) : (
                    <span className="fields-panel__badge">optional</span>
                  )}
                </div>
                <code>{shortenAnnotation(field.annotation)}</code>
                {field.description ? <p>{field.description}</p> : null}
                {fieldName === "payload" || fieldName === "response_schema" ? (
                  <textarea
                    rows={fieldName === "response_schema" ? 8 : 4}
                    value={node.fieldValues[fieldName] ?? ""}
                    onChange={(event) => updateFieldValue(fieldName, event.target.value)}
                    placeholder={
                      fieldName === "payload"
                        ? '{"days": 3, "reason": "family trip"}'
                        : '{"title": "TimeOffDecision", "properties": {...}}'
                    }
                  />
                ) : (
                  <input
                    value={node.fieldValues[fieldName] ?? ""}
                    onChange={(event) => updateFieldValue(fieldName, event.target.value)}
                    placeholder={
                      fieldName === "interrupt_id"
                        ? "auto or manager_approval"
                        : `Enter ${fieldName}`
                    }
                  />
                )}
              </section>
            ))}

            <code className="router-panel__preview">{formatRequestInputPreview(node)}</code>
          </section>

          <section className="router-panel__section">
            <h3>Gate settings</h3>

            <label className="router-panel__field">
              <span>Channel</span>
              <select
                value={node.channel}
                onChange={(event) =>
                  onChange({ channel: event.target.value as HitlChannel })
                }
              >
                <option value="chat">chat</option>
                <option value="dashboard">dashboard</option>
              </select>
            </label>

            {node.channel === "dashboard" ? (
              <label className="router-panel__field">
                <span>Assignee role</span>
                <input
                  value={node.assigneeRole ?? ""}
                  onChange={(event) =>
                    onChange({
                      assigneeRole: event.target.value || undefined,
                    })
                  }
                  placeholder="manager"
                />
              </label>
            ) : null}

            <label className="router-panel__field hitl-panel__checkbox">
              <input
                type="checkbox"
                checked={node.rerunOnResume}
                onChange={(event) => onChange({ rerunOnResume: event.target.checked })}
              />
              <span>Re-entrant gate (rerun on resume)</span>
            </label>

            <label className="router-panel__field hitl-panel__checkbox">
              <input
                type="checkbox"
                checked={node.conditional}
                onChange={(event) => onChange({ conditional: event.target.checked })}
              />
              <span>May pause (conditional)</span>
            </label>

            <label className="router-panel__field">
              <span>Response schema name</span>
              <input
                value={node.responseSchemaName ?? ""}
                onChange={(event) =>
                  onChange({
                    responseSchemaName: event.target.value || null,
                  })
                }
                placeholder="TimeOffDecision or free text"
              />
            </label>

            <label className="router-panel__field">
              <span>Outgoing routes</span>
              <textarea
                rows={4}
                value={routesText}
                onChange={(event) =>
                  onChange({ routes: parseRoutes(event.target.value) })
                }
                placeholder={"approved\nrejected\nrevise"}
              />
            </label>
            <p className="router-panel__hint">
              One route per line. Leave empty for a single default successor.
            </p>
          </section>
        </div>
      </aside>
    </>
  );
}
