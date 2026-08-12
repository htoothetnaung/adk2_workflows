import type { StateEntry, StateSetCanvasNodeData, StateValueKind } from "../types";
import { createStateEntry } from "../types";

type StateSetFieldsPanelProps = {
  node: StateSetCanvasNodeData;
  onChange: (patch: Partial<Pick<StateSetCanvasNodeData, "name" | "entries" | "label">>) => void;
  onClose: () => void;
};

function formatStatePreview(entries: StateEntry[]): string {
  const parts = entries
    .filter((entry) => entry.key.trim())
    .map((entry) => `${entry.key}: ${entry.value || "<empty>"}`);
  return parts.length > 0 ? `Event(state={ ${parts.join(", ")} })` : "Event(state={})";
}

export function StateSetFieldsPanel({ node, onChange, onClose }: StateSetFieldsPanelProps) {
  const updateEntry = (entryId: string, patch: Partial<StateEntry>) => {
    onChange({
      entries: node.entries.map((entry) =>
        entry.id === entryId ? { ...entry, ...patch } : entry,
      ),
    });
  };

  const addEntry = () => {
    onChange({ entries: [...node.entries, createStateEntry()] });
  };

  const removeEntry = (entryId: string) => {
    onChange({ entries: node.entries.filter((entry) => entry.id !== entryId) });
  };

  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="State set configuration">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">State Set</p>
            <h2>{node.name}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose}>
            ×
          </button>
        </header>

        <div className="fields-panel__body">
          <section className="router-panel__section">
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
                placeholder="process_input"
              />
            </label>
          </section>

          <section className="router-panel__section">
            <div className="router-panel__section-header">
              <h3>State keys</h3>
              <button type="button" className="router-panel__add" onClick={addEntry}>
                + Add key
              </button>
            </div>

            {node.entries.map((entry) => (
              <article key={entry.id} className="router-panel__route-card">
                <div className="router-panel__route-header">
                  <strong>{entry.key || "Unnamed key"}</strong>
                  <button
                    type="button"
                    className="router-panel__remove"
                    onClick={() => removeEntry(entry.id)}
                  >
                    Remove
                  </button>
                </div>

                <label className="router-panel__field">
                  <span>Key</span>
                  <input
                    value={entry.key}
                    onChange={(event) => updateEntry(entry.id, { key: event.target.value })}
                    placeholder="input"
                  />
                </label>

                <label className="router-panel__field">
                  <span>Value type</span>
                  <select
                    value={entry.kind}
                    onChange={(event) =>
                      updateEntry(entry.id, { kind: event.target.value as StateValueKind })
                    }
                  >
                    <option value="string">string</option>
                    <option value="number">number</option>
                    <option value="boolean">boolean</option>
                    <option value="json">json</option>
                  </select>
                </label>

                <label className="router-panel__field">
                  <span>Value</span>
                  <input
                    value={entry.value}
                    onChange={(event) => updateEntry(entry.id, { value: event.target.value })}
                    placeholder={
                      entry.kind === "string"
                        ? "{input}"
                        : entry.kind === "number"
                          ? "42"
                          : entry.kind === "boolean"
                            ? "true"
                            : '{"foo":"bar"}'
                    }
                  />
                </label>
              </article>
            ))}

            <code className="router-panel__preview">{formatStatePreview(node.entries)}</code>
          </section>
        </div>
      </aside>
    </>
  );
}
