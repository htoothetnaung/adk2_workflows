import type { ActionCanvasNodeData, ActionKind } from "../types";
import { ClassifierCallFieldsPanel } from "./ClassifierCallFieldsPanel";

type ActionFieldsPanelProps = {
  node: ActionCanvasNodeData;
  onChange: (
    patch: Partial<
      Pick<ActionCanvasNodeData, "name" | "kind" | "description" | "source" | "outputKey" | "systemPrompt" | "simulationMode" | "label">
    >,
  ) => void;
  onClose: () => void;
};

export function ActionFieldsPanel({ node, onChange, onClose }: ActionFieldsPanelProps) {
  if (node.classifierCall) return <ClassifierCallFieldsPanel node={node} onClose={onClose} />;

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
                <option value="jev">Jev policy adapter</option>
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
              <span>Output key</span>
              <input
                value={node.outputKey}
                onChange={(event) => onChange({ outputKey: event.target.value })}
                placeholder="validated_search_bank_policy"
              />
              <small>Downstream nodes can read this result from workflow state.</small>
            </label>

            {node.simulationMode === "llm" ? (
              <label className="router-panel__field">
                <span>Backend LLM simulation instructions</span>
                <textarea
                  value={node.systemPrompt}
                  readOnly
                  rows={9}
                  placeholder="Describe the production tool behavior and required structured output."
                />
                <small>This Action calls Luna and publishes a production-shaped simulated result. Edit the canonical prompt in the backend simulator.</small>
              </label>
            ) : null}

            {node.simulationMode === "jev_reranker" ? (
              <label className="router-panel__field">
                <span>Jev RAG re-ranking policy</span>
                <textarea value={node.systemPrompt} readOnly rows={9} />
                <small>Code performs a fast local shortlist, then Jev scores each query–passage pair for relevance, answer evidence, contradiction, and injection. Only canonical source text is returned.</small>
              </label>
            ) : null}

            <label className="router-panel__field">
              <span>{node.kind === "tool" ? "Tool reference" : node.kind === "jev" ? "Evaluation set" : "Function source"}</span>
              <textarea
                value={node.source}
                onChange={(event) => onChange({ source: event.target.value })}
                rows={node.kind === "function" ? 8 : 3}
                placeholder={
                  node.kind === "tool"
                    ? "my_package.tools.search_web"
                    : node.kind === "jev"
                      ? "rag | extraction | tool | selector | memory | browser"
                    : "def run_action(ctx):\n    ..."
                }
              />
            </label>
          </section>

          <p className="router-panel__hint">
            {node.kind === "tool"
              ? "Point this action at an ADK tool (callable, BaseTool, or toolset entry)."
              : node.kind === "jev"
                ? "Jev is a policy adapter: it returns typed judgements; the ADK2 workflow owns pass, retry, review, and block behavior."
                : "Use an arbitrary Python function/callable as a workflow step."}
          </p>
        </div>
      </aside>
    </>
  );
}
