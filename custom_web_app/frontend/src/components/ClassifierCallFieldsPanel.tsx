import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { ActionCanvasNodeData, ClassifierCallQuestion } from "../types";
import "./ClassifierFieldsPanel.css";

function QuestionCriteria({ criteria }: { criteria: ClassifierCallQuestion["criteria"] }) {
  if (criteria === "") return <p className="classifier-call-panel__criterion-text">Binary judgment: the classifier returns a probability that the condition described above holds.</p>;
  if (Array.isArray(criteria)) {
    return <ol className="classifier-call-panel__scale">{criteria.map((item, index) => <li key={`${index}-${item}`}><code>{index}</code><span>{item}</span></li>)}</ol>;
  }
  if (typeof criteria === "string") return <p className="classifier-call-panel__criterion-text">{criteria}</p>;
  return <ul className="classifier-call-panel__criteria">
    {Object.entries(criteria).map(([label, meaning]) => <li key={label}><code>{label}</code><span>{meaning}</span></li>)}
  </ul>;
}

export function ClassifierCallFieldsPanel({ node, onClose }: { node: ActionCanvasNodeData; onClose: () => void }) {
  const call = node.classifierCall;
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  if (!call) return null;
  return createPortal(<>
    <button type="button" className="fields-panel__backdrop classifier-panel__backdrop" aria-label="Close classifier FunctionNode inspector" onClick={onClose} />
    <aside className="fields-panel classifier-panel classifier-call-panel" role="dialog" aria-modal="true" aria-label="Classifier FunctionNode details">
      <header className="fields-panel__header">
        <div>
          <p className="fields-panel__eyebrow">ADK 2.14 · FunctionNode + BaseClassifier</p>
          <h2>{node.name}</h2>
        </div>
        <button type="button" className="fields-panel__close" onClick={onClose} aria-label="Close classifier FunctionNode inspector">×</button>
      </header>

      <div className="fields-panel__body classifier-call-panel__body">
        <p className="classifier-panel__summary">This is a FunctionNode that calls <code>{call.method}</code>—not a native ClassifierNode.</p>

        <section className="classifier-call-panel__overview" aria-label="Classifier call summary">
          <div><span>Call style</span><strong>{call.questions.length} question{call.questions.length === 1 ? "" : "s"} in one call</strong></div>
          <div><span>Provider</span><strong>{call.provider ?? "Configured classifier"}{call.model ? ` · ${call.model}` : ""}</strong></div>
          <div><span>FunctionNode input</span><p>{call.inputSummary}</p></div>
          <div><span>Saved workflow state</span><p>{call.outputStateKeys.length ? call.outputStateKeys.map(key => <code key={key}>{key}</code>) : "The function returns a route/result without a named answer-state key."}</p></div>
          <div><span>What happens next</span><p>{call.nextStep}</p></div>
        </section>

        <section className="classifier-call-panel__questions" aria-label="Questions passed to BaseClassifier.classify">
          <h3>Exact questions evaluated</h3>
          <p className="classifier-call-panel__source-note">These are serialized from the selected backend graph, so the drawer reflects the definitions used by that workflow configuration.</p>
          <ol>
            {call.questions.map((question) => <li className="classifier-call-panel__question" key={question.name}>
              <div className="classifier-call-panel__question-heading">
                <h4><code>{question.name}</code></h4>
                <span>{question.type}</span>
              </div>
              <p className="classifier-call-panel__instructions">{question.instructions}</p>
              <p className="classifier-call-panel__criteria-label">{question.type === "Score" ? "Score levels" : "Allowed answers and meanings"}</p>
              <QuestionCriteria criteria={question.criteria} />
            </li>)}
          </ol>
        </section>
      </div>
    </aside>
  </>, document.body);
}
