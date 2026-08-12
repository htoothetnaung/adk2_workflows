import type { ActionCanvasNodeData, ActionKind } from "../types";

type ActionFieldsPanelProps = {
  node: ActionCanvasNodeData;
  onChange: (
    patch: Partial<
      Pick<ActionCanvasNodeData, "name" | "kind" | "description" | "source" | "label">
    >,
  ) => void;
  onClose: () => void;
};

export function ActionFieldsPanel({ node, onChange, onClose }: ActionFieldsPanelProps) {
  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="Action configuration">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">Action</p>
            <h2>{node.name}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose}>
            ×
          </button>
        </header>

        <div className="fields-panel__body">
          <section className="router-panel__section">
            <label className="router-panel__field">
              <span>Name</span>
              <input
                value={node.name}
                onChange={(event) =>
                  onChange({
                    name: event.target.value,
                    label: event.target.value,
                  })
                }
                placeholder="run_action"
              />
            </label>

            <label className="router-panel__field">
              <span>Kind</span>
              <select
                value={node.kind}
                onChange={(event) =>
                  onChange({ kind: event.target.value as ActionKind })
                }
              >
                <option value="function">Function</option>
                <option value="tool">Tool</option>
              </select>
            </label>

            <label className="router-panel__field">
              <span>Description</span>
              <textarea
                value={node.description}
                onChange={(event) => onChange({ description: event.target.value })}
                rows={3}
                placeholder={
                  node.kind === "tool"
                    ? "What this tool does"
                    : "What this function does"
                }
              />
            </label>

            <label className="router-panel__field">
              <span>{node.kind === "tool" ? "Tool reference" : "Function source"}</span>
              <textarea
                value={node.source}
                onChange={(event) => onChange({ source: event.target.value })}
                rows={node.kind === "function" ? 8 : 3}
                placeholder={
                  node.kind === "tool"
                    ? "my_package.tools.search_web"
                    : "def run_action(ctx):\n    ..."
                }
              />
            </label>
          </section>

          <p className="router-panel__hint">
            {node.kind === "tool"
              ? "Point this action at an ADK tool (callable, BaseTool, or toolset entry)."
              : "Use an arbitrary Python function/callable as a workflow step."}
          </p>
        </div>
      </aside>
    </>
  );
}
