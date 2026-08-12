import type { WhileCanvasNodeData } from "../types";

type WhileFieldsPanelProps = {
  node: WhileCanvasNodeData;
  onChange: (
    patch: Partial<
      Pick<WhileCanvasNodeData, "name" | "condition" | "maxIterations" | "label">
    >,
  ) => void;
  onClose: () => void;
};

export function WhileFieldsPanel({ node, onChange, onClose }: WhileFieldsPanelProps) {
  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel" role="dialog" aria-label="While loop configuration">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">While</p>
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
                placeholder="loop_until_done"
              />
            </label>

            <label className="router-panel__field">
              <span>Condition</span>
              <textarea
                value={node.condition}
                onChange={(event) => onChange({ condition: event.target.value })}
                rows={3}
                placeholder={'{{state.iteration}} < 5'}
              />
            </label>

            <label className="router-panel__field">
              <span>Max iterations</span>
              <input
                type="number"
                min={1}
                value={node.maxIterations}
                onChange={(event) => {
                  const next = Number.parseInt(event.target.value, 10);
                  onChange({
                    maxIterations: Number.isFinite(next) && next > 0 ? next : 1,
                  });
                }}
              />
            </label>
          </section>

          <p className="router-panel__hint">
            Connect <code>body</code> to the loop body and <code>exit</code> to the path
            taken when the condition fails or the iteration limit is reached.
          </p>
        </div>
      </aside>
    </>
  );
}
