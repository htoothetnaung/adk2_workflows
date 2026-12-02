import { useMemo, useState } from "react";

type Scenario = {
  label: string;
  purpose: string;
  placement: string;
  prompt: string;
};

const SCENARIOS: Record<string, Scenario> = {
  rag: { label: "RAG evidence gate", purpose: "Rank passages and reject irrelevant or injected evidence before generation.", placement: "After retrieval → before answer agent", prompt: "What is the refund policy for a duplicate charge?" },
  extraction: { label: "Document extraction verifier", purpose: "Check extracted fields against source text before saving.", placement: "After OCR/parser → before persistence", prompt: "Verify the invoice total and supplier fields." },
  tool: { label: "Tool response validator", purpose: "Validate API, web-search, and extraction results before an agent acts.", placement: "Immediately after any tool result", prompt: "Look up the current status of transfer TX-104." },
  selector: { label: "Tool and skill selector", purpose: "Choose the best capability from a large catalog.", placement: "Before tool invocation", prompt: "Find the latest refund policy and cite the source." },
  memory: { label: "Memory admission", purpose: "Keep only stable, safe conversational facts.", placement: "At the memory write boundary", prompt: "Remember that my preferred statement language is English." },
  browser: { label: "Browser action gate", purpose: "Verify a proposed click or submit before computer-use execution.", placement: "After page observation → before action", prompt: "Open the refund policy page, but do not submit any form." },
};

export function JevResearchPanel() {
  const [scenario, setScenario] = useState("rag");
  const [request, setRequest] = useState(SCENARIOS.rag.prompt);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const selected = useMemo(() => SCENARIOS[scenario], [scenario]);

  async function run() {
    setBusy(true);
    try {
      const response = await fetch("/api/jev/evaluate", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ scenario, request }),
      });
      setResult(await response.json());
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="jev-research">
      <header className="jev-research__header">
        <div>
          <p className="jev-research__eyebrow">ADK2 + TypeSafe / Jev</p>
          <h1>Policy layer research lab</h1>
          <p>Standalone TypeSafe evaluations and legacy custom policies—not the native ClassifierNode. Graph versions run inside ADK FunctionNodes, but their mapping/policy logic is application code. Use Workflow canvas for native ClassifierNode data flow.</p>
        </div>
        <span className="jev-research__badge">FunctionNode adapter · bounded routes</span>
      </header>
      <section className="jev-research__grid">
        <aside className="jev-research__scenarios">
          <h2>Evaluation sets</h2>
          {Object.entries(SCENARIOS).map(([key, item]) => (
            <button key={key} className={key === scenario ? "jev-scenario jev-scenario--active" : "jev-scenario"} onClick={() => { setScenario(key); setRequest(item.prompt); setResult(null); }}>
              <strong>{item.label}</strong><small>{item.placement}</small>
            </button>
          ))}
        </aside>
        <section className="jev-research__workspace">
          <div className="jev-research__card">
            <h2>{selected.label}</h2>
            <p>{selected.purpose}</p>
            <label>Test request or observation<textarea value={request} onChange={(event) => setRequest(event.target.value)} rows={4} /></label>
            <div className="jev-research__controls"><button className="jev-research__run" onClick={() => void run()} disabled={busy}>{busy ? "Evaluating…" : "Run live Jev evaluation"}</button></div>
          </div>
          <div className="jev-research__card">
            <h2>Decision output</h2>
            {result ? <pre>{JSON.stringify(result, null, 2)}</pre> : <p className="jev-research__empty">Run a scenario to see confidence-bearing answers and the ADK2 route.</p>}
          </div>
        </section>
      </section>
    </main>
  );
}
