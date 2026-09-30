import { HITL_REQUEST_INPUT_FIELDS, type HitlCanvasNodeData } from "../types";
import type { HitlInterruptMode, HitlResponseType, HitlTargetSystem } from "../types/hitl";
import { HitlExternalIntegrationFields } from "./HitlExternalIntegrationFields";
import { HitlInternalRecipientFields } from "./HitlInternalRecipientFields";
import {
  ADK_REQUEST_INPUT_FUNCTION_NAME,
  DEFAULT_OBJECT_SCHEMA,
  HITL_RESPONSE_TYPE_LABELS,
  buildHitlResponseSchema,
  createDefaultExternalIntegration,
  createDefaultInternalTarget,
  createHitlRoute,
  formatHumanInputContractPreview,
  formatRequestInputPreview,
  hitlConfigHints,
  tryParseJson,
} from "./hitl/hitlConfig";

type HitlFieldsPanelProps = {
  node: HitlCanvasNodeData;
  onChange: (patch: Partial<HitlCanvasNodeData>) => void;
  onClose: () => void;
};

const RESPONSE_TYPES = Object.keys(HITL_RESPONSE_TYPE_LABELS) as HitlResponseType[];

function patchSchemaFromNode(
  node: HitlCanvasNodeData,
  next: Partial<
    Pick<HitlCanvasNodeData, "responseType" | "choiceOptions" | "schemaText">
  >,
): Partial<HitlCanvasNodeData> {
  const responseType = next.responseType ?? node.responseType;
  const choiceOptions = next.choiceOptions ?? node.choiceOptions;
  let schemaText = next.schemaText ?? node.schemaText;

  if (next.responseType === "object" && !schemaText.trim()) {
    schemaText = JSON.stringify(DEFAULT_OBJECT_SCHEMA, null, 2);
  }
  if (
    next.responseType === "custom" &&
    !schemaText.trim() &&
    node.responseSchema
  ) {
    schemaText = JSON.stringify(node.responseSchema, null, 2);
  }
  if (
    next.responseType === "choice" ||
    next.responseType === "multiple_choice"
  ) {
    if (choiceOptions.length === 0) {
      const seeded = ["option_1"];
      const built = buildHitlResponseSchema(responseType, seeded, schemaText);
      return {
        ...next,
        choiceOptions: seeded,
        schemaText,
        responseSchema: built.schema,
        responseSchemaName: built.name,
      };
    }
  }

  const built = buildHitlResponseSchema(responseType, choiceOptions, schemaText);
  return {
    ...next,
    schemaText,
    responseSchema: built.schema,
    responseSchemaName: built.name,
  };
}

export function HitlFieldsPanel({ node, onChange, onClose }: HitlFieldsPanelProps) {
  const internalTarget = node.internalTarget ?? createDefaultInternalTarget();
  const externalIntegration =
    node.externalIntegration ?? createDefaultExternalIntegration();
  const hints = hitlConfigHints({
    ...node,
    internalTarget,
    externalIntegration,
  });
  const contract = formatHumanInputContractPreview(node);
  const showChoiceOptions =
    node.responseType === "choice" || node.responseType === "multiple_choice";
  const showSchemaEditor =
    node.responseType === "object" || node.responseType === "custom";

  const updateChoiceOption = (index: number, value: string) => {
    const choiceOptions = node.choiceOptions.map((option, optionIndex) =>
      optionIndex === index ? value : option,
    );
    onChange(patchSchemaFromNode(node, { choiceOptions }));
  };

  const addChoiceOption = () => {
    onChange(
      patchSchemaFromNode(node, {
        choiceOptions: [...node.choiceOptions, `option_${node.choiceOptions.length + 1}`],
      }),
    );
  };

  const removeChoiceOption = (index: number) => {
    onChange(
      patchSchemaFromNode(node, {
        choiceOptions: node.choiceOptions.filter((_, optionIndex) => optionIndex !== index),
      }),
    );
  };

  const addRoute = () => {
    onChange({
      routes: [
        ...node.routes,
        createHitlRoute({
          route: `route_${node.routes.length + 1}`,
          label: `Route ${node.routes.length + 1}`,
        }),
      ],
    });
  };

  const updateRoute = (
    routeId: string,
    patch: Partial<Pick<(typeof node.routes)[number], "route" | "label">>,
  ) => {
    onChange({
      routes: node.routes.map((route) =>
        route.id === routeId ? { ...route, ...patch } : route,
      ),
    });
  };

  const removeRoute = (routeId: string) => {
    onChange({
      routes: node.routes.filter((route) => route.id !== routeId),
    });
  };

  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="Human input configuration">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">RequestInput</p>
            <h2>{node.name}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose}>
            ×
          </button>
        </header>

        <div className="fields-panel__body">
          <section className="router-panel__section">
            <h3>HITL Request</h3>
            <label className="router-panel__field">
              <span>Function name</span>
              <input
                value={node.name}
                onChange={(event) =>
                  onChange({
                    name: event.target.value,
                    label: event.target.value,
                  })
                }
                placeholder="human_review"
              />
            </label>

            <label className="router-panel__field">
              <span>Message</span>
              <textarea
                value={node.message}
                onChange={(event) => onChange({ message: event.target.value })}
                rows={4}
                placeholder="Please provide the customer's preferred delivery date."
              />
            </label>
          </section>

          <section className="router-panel__section">
            <h3>Response type</h3>
            <p className="router-panel__hint">
              Stored as JSON Schema for ADK <code>response_schema</code>. Null / Any is
              represented by empty custom schema.
            </p>

            <label className="router-panel__field">
              <span>Type</span>
              <select
                value={node.responseType}
                onChange={(event) =>
                  onChange(
                    patchSchemaFromNode(node, {
                      responseType: event.target.value as HitlResponseType,
                    }),
                  )
                }
              >
                {RESPONSE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {HITL_RESPONSE_TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
            </label>

            {showChoiceOptions ? (
              <div className="router-panel__section">
                <div className="router-panel__section-header">
                  <h3>Options</h3>
                  <button type="button" className="router-panel__add" onClick={addChoiceOption}>
                    + Add option
                  </button>
                </div>
                {node.choiceOptions.map((option, index) => (
                  <article key={`option-${index}`} className="router-panel__route-card">
                    <div className="router-panel__route-header">
                      <strong>Option {index + 1}</strong>
                      <button
                        type="button"
                        className="router-panel__remove"
                        onClick={() => removeChoiceOption(index)}
                      >
                        Remove
                      </button>
                    </div>
                    <label className="router-panel__field">
                      <span>Value</span>
                      <input
                        value={option}
                        onChange={(event) => updateChoiceOption(index, event.target.value)}
                        placeholder="approve"
                      />
                    </label>
                  </article>
                ))}
              </div>
            ) : null}

            {showSchemaEditor ? (
              <label className="router-panel__field">
                <span>
                  {node.responseType === "object" ? "Object schema" : "Custom JSON Schema"}
                </span>
                <textarea
                  rows={10}
                  value={node.schemaText}
                  onChange={(event) => {
                    const schemaText = event.target.value;
                    const parsed = tryParseJson(schemaText);
                    if (schemaText.trim() && parsed.error) {
                      onChange({ schemaText });
                      return;
                    }
                    onChange(patchSchemaFromNode(node, { schemaText }));
                  }}
                  placeholder={JSON.stringify(DEFAULT_OBJECT_SCHEMA, null, 2)}
                />
              </label>
            ) : null}

            <code className="router-panel__preview">
              {JSON.stringify(node.responseSchema ?? null, null, 2)}
            </code>
          </section>

          <section className="router-panel__section">
            <label className="router-panel__field">
              <span>Payload (JSON)</span>
              <textarea
                rows={5}
                value={node.payload}
                onChange={(event) => onChange({ payload: event.target.value })}
                placeholder={'{"customer": {"name": "Alice"}, "amount": 1500}'}
              />
            </label>
            <p className="router-panel__hint">
              Context for the human/UI. Not the response schema, and not external
              integration metadata.
            </p>
          </section>

          <section className="router-panel__section">
            <h3>Target system</h3>
            <p className="router-panel__hint">
              Integration metadata. Both targets are the same ADK{" "}
              <code>RequestInput</code>.
            </p>
            <label className="router-panel__field">
              <span>Target System</span>
              <select
                value={node.targetSystem}
                onChange={(event) => {
                  const targetSystem = event.target.value as HitlTargetSystem;
                  onChange({
                    targetSystem,
                    internalTarget:
                      node.internalTarget ?? createDefaultInternalTarget(),
                    externalIntegration:
                      node.externalIntegration ?? createDefaultExternalIntegration(),
                  });
                }}
              >
                <option value="internal">Internal</option>
                <option value="external">External</option>
              </select>
            </label>
          </section>

          {node.targetSystem === "internal" ? (
            <HitlInternalRecipientFields
              value={internalTarget}
              onChange={(next) => onChange({ internalTarget: next })}
            />
          ) : (
            <HitlExternalIntegrationFields
              value={externalIntegration}
              onChange={(next) => onChange({ externalIntegration: next })}
            />
          )}

          <section className="router-panel__section">
            <h3>Interrupt ID</h3>
            <p className="router-panel__hint">
              This is not the canvas node id. Auto lets ADK set{" "}
              <code>function_call.id</code> at runtime.
            </p>
            <label className="router-panel__field">
              <span>Mode</span>
              <select
                value={node.interruptMode}
                onChange={(event) => {
                  const interruptMode = event.target.value as HitlInterruptMode;
                  onChange({
                    interruptMode,
                    interruptId: interruptMode === "auto" ? "auto" : "",
                  });
                }}
              >
                <option value="auto">Auto</option>
                <option value="custom">Custom</option>
              </select>
            </label>
            {node.interruptMode === "custom" ? (
              <label className="router-panel__field">
                <span>ADK interrupt_id</span>
                <input
                  value={node.interruptId === "auto" ? "" : node.interruptId}
                  onChange={(event) => onChange({ interruptId: event.target.value })}
                  placeholder="human_review"
                />
              </label>
            ) : null}
          </section>

          <section className="router-panel__section">
            <div className="router-panel__section-header">
              <h3>Outgoing routes</h3>
              <button type="button" className="router-panel__add" onClick={addRoute}>
                + Add route
              </button>
            </div>
            <p className="router-panel__hint">
              Optional. Empty means a single unlabeled successor. Routes describe a later{" "}
              <code>Event(route=…)</code>, not RequestInput itself.
            </p>
            {node.routes.map((route) => (
              <article key={route.id} className="router-panel__route-card">
                <div className="router-panel__route-header">
                  <strong>{route.label || route.route || "Unnamed route"}</strong>
                  <button
                    type="button"
                    className="router-panel__remove"
                    onClick={() => removeRoute(route.id)}
                  >
                    Remove
                  </button>
                </div>
                <label className="router-panel__field">
                  <span>Route value</span>
                  <input
                    value={route.route}
                    onChange={(event) => updateRoute(route.id, { route: event.target.value })}
                    placeholder="approve"
                  />
                </label>
                <label className="router-panel__field">
                  <span>Label</span>
                  <input
                    value={route.label}
                    onChange={(event) => updateRoute(route.id, { label: event.target.value })}
                    placeholder="Approve"
                  />
                </label>
              </article>
            ))}
          </section>

          <section className="router-panel__section">
            <h3>ADK RequestInput fields</h3>
            <div className="router-panel__ref-grid">
              {Object.values(HITL_REQUEST_INPUT_FIELDS).map((field) => (
                <div key={field.name} className="router-panel__ref-item">
                  <strong>{field.name}</strong>
                  <span>{field.description}</span>
                </div>
              ))}
            </div>
            <code className="router-panel__preview">{formatRequestInputPreview(node)}</code>
          </section>

          <section className="router-panel__section">
            <h3>Runtime contract</h3>
            <p className="router-panel__hint">
              Eventual integration identifies <code>{ADK_REQUEST_INPUT_FUNCTION_NAME}</code>{" "}
              and uses <code>function_call.id</code> as <code>interrupt_id</code>. The
              builder does not execute this.
            </p>
            <code className="router-panel__preview">
              {JSON.stringify(contract, null, 2)}
            </code>
          </section>

          {hints.length > 0 ? (
            <section className="router-panel__section">
              {hints.map((hint) => (
                <p key={hint} className="router-panel__hint hitl-panel__hint">
                  {hint}
                </p>
              ))}
            </section>
          ) : null}
        </div>
      </aside>
    </>
  );
}
