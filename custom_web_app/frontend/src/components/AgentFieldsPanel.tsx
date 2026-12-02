import type { FieldInfo } from "../types";

type AgentFieldsPanelProps = {
  nodeName: string;
  fields: Record<string, FieldInfo>;
  values: Record<string, string>;
  onChange: (fieldName: string, value: string) => void;
  onClose: () => void;
};

const MODEL_OPTIONS = ["gpt-6-luna"];
const MODE_OPTIONS = ["Chat", "Task", "Structured output"];
const REASONING_OPTIONS = ["Low", "Medium", "High"];

const AGENT_EXAMPLES: Record<string, { description: string; instruction: string }> = {
  intent_router: {
    description: "Routes the request to the right Atenxion specialist.",
    instruction: "Analyze the latest customer message and hand it to exactly one Atenxion specialist. Do not answer the request yourself. Preserve the original request when routing.",
  },
  transaction_query: {
    description: "Looks up transaction and payment status.",
    instruction: "Answer questions about past transactions and transfer status using the supplied account or transaction evidence. Do not initiate money movement.",
  },
  transaction_execute: {
    description: "Handles requested money movement actions.",
    instruction: "Handle transfers, payments, and refund requests only after the required verification and tool evidence are present. Never claim a side effect occurred when it did not.",
  },
  products_info: {
    description: "Answers product, fee, rate, and eligibility questions.",
    instruction: "Answer Atenxion Bank product questions from validated policy evidence. If the evidence is missing or ambiguous, state the limitation and ask for the specific product detail needed.",
  },
  account_support: {
    description: "Helps with login, profile, and account access.",
    instruction: "Help with account access, login, locked-account, and profile questions. Give safe recovery steps and never ask for passwords, PINs, or full credentials.",
  },
  document_task: {
    description: "Extracts and verifies uploaded document fields.",
    instruction: "Use the document extraction result and source evidence to answer the request. Distinguish a final payable total from subtotal and tax, and flag unsupported fields for review.",
  },
};

function exampleFor(nodeName: string): { description: string; instruction: string } {
  const normalized = nodeName.toLowerCase();
  const key = Object.keys(AGENT_EXAMPLES).find((candidate) => normalized.includes(candidate));
  return key ? AGENT_EXAMPLES[key] : {
    description: "AI Assistant Agent",
    instruction: "Describe this agent's role, scope, and response style.",
  };
}

function valueOrDefault(values: Record<string, string>, key: string, fallback: string): string {
  return values[key] ?? fallback;
}

/** Atenxion-shaped Agent settings; reflected ADK fields stay out of the main drawer. */
export function AgentFieldsPanel({
  nodeName,
  fields: _fields,
  values,
  onChange,
  onClose,
}: AgentFieldsPanelProps) {
  const set = (key: string, value: string) => onChange(key, value);
  const example = exampleFor(nodeName);

  return (
    <>
      <button type="button" className="fields-panel__backdrop" onClick={onClose} />
      <aside className="fields-panel agent-fields-panel" role="dialog" aria-label="Agent settings">
        <header className="fields-panel__header">
          <div>
            <p className="fields-panel__eyebrow">Agent</p>
            <h2>{nodeName}</h2>
          </div>
          <button type="button" className="fields-panel__close" onClick={onClose} aria-label="Close agent settings">×</button>
        </header>

        <div className="fields-panel__body">
          <section className="agent-fields-panel__section">
            <h3>General</h3>
            <label className="agent-fields-panel__field"><span>Model</span><select value={valueOrDefault(values, "model", "gpt-6-luna")} onChange={(event) => set("model", event.target.value)}>{MODEL_OPTIONS.map((option) => <option key={option} value={option}>{option}</option>)}</select></label>
            <label className="agent-fields-panel__field"><span>Mode</span><select value={valueOrDefault(values, "mode", "Chat")} onChange={(event) => set("mode", event.target.value)}>{MODE_OPTIONS.map((option) => <option key={option}>{option}</option>)}</select></label>
            <label className="agent-fields-panel__field"><span>Description</span><input value={valueOrDefault(values, "description", example.description)} onChange={(event) => set("description", event.target.value)} placeholder="What this agent does" /></label>
            <label className="agent-fields-panel__field"><span>Instruction</span><textarea value={values.instruction ?? values.instruction_text ?? example.instruction} onChange={(event) => set("instruction", event.target.value)} placeholder="Tell the agent what to do, its scope, and how it should respond." rows={7} /></label>
            <label className="agent-fields-panel__field"><span>Output key</span><input value={valueOrDefault(values, "output_key", nodeName)} onChange={(event) => set("output_key", event.target.value)} placeholder="agent output key" /></label>
          </section>

          <section className="agent-fields-panel__section agent-fields-panel__section--compact">
            <h3>Generation</h3>
            <label className="agent-fields-panel__toggle"><span><strong>Generate suggested questions</strong><small>Offer starter prompts in the chat interface.</small></span><input type="checkbox" checked={valueOrDefault(values, "suggested_questions", "false") === "true"} onChange={(event) => set("suggested_questions", String(event.target.checked))} /></label>
            <label className="agent-fields-panel__field"><span>Reasoning effort</span><select value={valueOrDefault(values, "reasoning_effort", "Low")} onChange={(event) => set("reasoning_effort", event.target.value)}>{REASONING_OPTIONS.map((option) => <option key={option}>{option}</option>)}</select></label>
            <label className="agent-fields-panel__field"><span>Max output tokens</span><input type="number" min={256} step={256} value={valueOrDefault(values, "max_output_tokens", "4096")} onChange={(event) => set("max_output_tokens", event.target.value)} /></label>
          </section>

          <details className="agent-fields-panel__advanced"><summary>Tools &amp; skills</summary><p>Attach tools and skills from the node’s action controls. Keep agent instructions focused on the role; tool response validation belongs in a Jev Decision node.</p></details>
        </div>
      </aside>
    </>
  );
}
