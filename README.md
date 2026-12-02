# Google ADK 2.0 research

## Current presentation: problem-led workflows

New separate example: **10 · Verify extracted image fields** compares candidate
invoice fields against the original image. Run a real extraction Agent first,
or supply an existing OCR result (including a deliberately wrong total) and see
the per-field checks route to supported or review. OpenAI Decisions/Gemini image
verifiers are selectable. See the [workflow and two-minute walkthrough](image_field_verification/README.md).

The canvas workflow selector has **1 Opinionated workflows**, **2 Avoid unnecessary generation**, **3 Invoice image (unchanged)**, **4 Browser research (unchanged)**, **5 Clarify before choosing**, **6 Evidence sufficiency**, **7 Completion verification**, **8 Trace regression checks**, **9 Tone scoring**, **10 Invoice-field verification**, and **11 Capability selection with typed arguments**. Problem-led chains support selectable OpenAI Decisions / Gemini LlmClassifier / Jev providers where applicable; capability dispatch defaults to Jev. Generative Agent workers remain separate from the decision provider.

Use **Load graph → choose case/provider → Apply workflow → Test Agent**. Read the [current walkthrough and native code examples](presentation_workflows/README.md) first. The earlier router/provider matrix, seven-pattern workbench and custom-control demos below remain historical research references, **not presentation-menu entries**. No invoice or browser implementation was changed by this restructuring.

```bash
uv sync --locked --group dev --group browser
npm --prefix custom_web_app/frontend ci
npm --prefix custom_web_app/frontend run build
ADK_PORT=8031 uv run python -m custom_web_app.main
```

Open <http://127.0.0.1:8031/explorer/>. Restart after updating `.env` or backend code. Runtime inference uses real endpoints; synthetic evidence is explicitly labelled. Research stays on ADK **2.14.0**; production Atenxion migration is separate.

## Browser decision benchmark

Choose **Browser research · Verify completion** in the existing canvas, then **Load graph → Test Agent**. The [ADK 2.14 browser benchmark](browser_decision_benchmark/README.md) adds real Chromium navigation, five actual backend variants, native completion/retry routing, independent grades, same-evidence replay, a US$5 scheduling budget, SQLite/SSE and JSON/CSV reports. See the [five-minute demonstration](browser_decision_benchmark/DEMO_SCRIPT.md). The current OpenAI key failed authentication during validation; refresh it before running the full live comparison.

## Historical research: native ADK input and routing

The classifier demo now connects START directly to native ClassifierNode; the old configurable dot-path mapper was removed. Load **Native ADK · edge input + state binding** to inspect native FunctionNode parameter binding. See [actual code, native/application boundaries and whole-repo audit exceptions](NATIVE_ADK_DATA_FLOW.md). The backend enforces ADK 2.14.0 at startup and validates loaded root types. Older custom policy examples remain explicitly labelled—not misrepresented as built-in classifiers.

## Reading this codebase before the showcase

Start with the [two-level reading roadmap](READING_ROADMAP.md): a 45-minute essential path, a two-hour system/code walkthrough, exact source anchors, request traces, debugging notes and a November 4 rehearsal checklist. It distinguishes understanding the implementation from presenting the audience story below.

## Historical audience walkthrough (superseded by the current presentation above)

Use the numbered beginner demos in the existing canvas: **1 · Agent chooses a specialist**, **2 · Classifier chooses a specialist**, then **3 · Is this invoice image usable?** Each now explains Input → Decision → Agent work before showing technical details. Advanced recipes remain in a separate selector group.

**Compatibility boundary:** research is pinned to ADK **2.14.0**; the adjacent Atenxion backend currently pins **2.8.0** and does not yet expose a native classifier node in its schema/compiler. The demos align with its Agent/state/branch patterns, not an already-completed production integration. See [workflow explanations, backend mapping and presenter runbook](SHOWCASE_GUIDE.md).

## Archived workbench (source/API retained; removed from presentation menu)

For applications beyond intent routing, choose **4 · Seven decision innovations** in the existing workflow selector. The [Beyond routing workbench](decision_innovation_lab/README.md) adds source-value selection, approved-answer reuse, material-change detection, context selection, bounded stopping, outcome verification and interaction behaviour. Choose a case/provider, Apply workflow, then Test Agent. Runs show observed calls, typed answers, Agent steps and selected work—not invented cost savings.

## ADK 2.14 upgrade

All three Python project manifests and lockfiles pin **2.14.0**, including the
standalone decision-provider and bank demos. Text/JSON decisions now use
`google.adk.integrations.openai.OpenAIDecisionsClassifier` through the native
client configuration; the former custom OpenAI BaseClassifier was removed.
The native adapter is currently text/JSON-only, so OpenAI image workflows retain
a separate image extension. Jev and Gemini continue using their native adapters.
See [migration details, code boundaries and validation](ADK_2_14_UPGRADE.md).
Historical live benchmark exports retain the actual ADK version used when run.

## Unified classifier drawer

In **Workflow canvas**, choose **Unified classifier · selectable provider** and
load the graph. Click its Classifier card to configure native ADK 2.14
Choice/Binary questions with Jev, Gemini or OpenAI Decisions. Test the node
directly, or **Apply to loaded demo** before using Test Agent. The three older
simple provider packages remain compatible but share one toolbar entry now.
See [configuration, limits and multi-agent placements](classifier_builder/README.md).

## Image decision workflow

Choose **Image intake · visual gate + specialist agents** in the same canvas.
Upload a PNG/JPEG or select a synthetic fixture, then watch a native ClassifierNode
select an extraction, re-upload or review Agent. The classifier provider is
selectable: OpenAI Decisions or Gemini LlmClassifier. Jev remains text/JSON-only;
its dreamer-ready image bridge has been removed. Both the gate and selected Agent receive actual image content.
See [setup, testing, provider boundaries and Atenxion integration](image_decision_demo/README.md).

## Voice decision lab

The existing custom explorer now includes a **Voice decision lab** tab: real
Jev/OpenAI/Gemini behaviour decisions while a read-only demo lookup runs, with
`ClassifierNode`, batched `classify()`, a regular ADK Agent baseline, and a
GPT-Live-only baseline. See [setup and walkthrough](voice_decision_demo/README.md).
Microphone sessions need OpenAI GPT-Live access; typed decision inspection needs
only the selected provider. Production Atenxion voice adapters are unchanged.

The `jev_policy_workflow/` example shows the smallest useful Atenxion-style
integration of TypeSafe/Jev with ADK2:

`tool action -> Jev policy action -> pass/retry/review/block`

Jev runs as an ordinary `FunctionNode` action adapter. The retry path is an
existing routed ADK2 edge with an explicit retry budget; no new graph runtime
or node type is required.

```bash
uv sync
adk web jev_policy_workflow
```

See [`jev_policy_workflow/README.md`](jev_policy_workflow/README.md) for live
API setup, the local deterministic fixture, and tests.

## Jev research suite

`jev_research_suite/` is a deliberately small ADK2 showcase for the highest-value
TypeSafe integration points: RAG evidence ranking and injection filtering,
document extraction verification, generic tool-result validation, tool/skill
selection, memory admission, and browser-action safety. Each scenario uses a
Jev evaluation set and returns a typed result; ADK2 still owns routing, retry
budgets, human review, and side effects.

Run the live Jev research demo:

```bash
cd google-adk-2.0
uv sync
set -a; source ../jev_research/.env; set +a
uv run adk web jev_research_suite
```

In the ADK web chat, use `rag: duplicate charge refund policy`,
`extract: verify invoice total`, `tool: lookup transfer TX-104`,
`selector: find the refund policy`, `memory: remember my preferred language is English`,
or `browser: open the refund policy page`.

The server reads the TypeSafe key from the environment; the key is never sent
to the browser:

```bash
export TYPESAFE_DEFAULT_MODEL=jev-latest
uv run adk web jev_research_suite
```

Start the custom ADK2 backend and frontend for the visual builder plus the Jev
research lab tab:

```bash
# terminal 1
cd google-adk-2.0
set -a; source ../jev_research/.env; set +a
uv run uvicorn custom_web_app.main:create_app --factory --reload --port 8000

# terminal 2
cd google-adk-2.0/custom_web_app/frontend
npm run dev
```

Then open `http://127.0.0.1:5173/explorer/`. The backend endpoints are
`GET /api/jev/scenarios`, `GET /api/jev/evaluations`, and
`POST /api/jev/evaluate`. A real tool response can be passed as the request
body's `state` field, so the same policy adapter can sit after Atenxion's RAG,
extraction, API, web-search, or browser tool without a database connection.

The **Workflow canvas** also has a backend graph selector. Choose **Jev
research suite**, **Jev bounded policy**, **OpenAI + Gemini decision control
plane**, or **Atenxion Bank Agent Chain**, then
click **Load ADK2 graph** to render the actual serialized ADK2 nodes and routed
edges from
`GET /api/agents/{agent_name}/graph`.

## OpenAI + Gemini decision control plane

`decision_provider_chain/` is available directly inside the same custom
explorer. It is a live ADK 2.14 workflow: OpenAI Decisions performs the
multimodal batched audit and recovery Choice, while Gemini's ADK
`LlmClassifier` verifies the resulting outcome. The shared UI renders its
actual classifier nodes and the Test Agent drawer exposes provider judgments,
probabilities, routes, and the full ADK event trace.

Configure `OPENAI_API_KEY` and `GOOGLE_API_KEY` in `google-adk-2.0/.env`, start
the custom backend/frontend as above, choose **OpenAI + Gemini decision control
plane**, and click **Test Agent**. Use prompts containing one of the backend
scenario names (`safe_research`, `risky_refund`, `ui_state_mismatch`,
`unsupported_claim`, `retrieval_conflict`, or `sensitive_output`) to select a
trajectory. There is no separate dashboard or mock provider mode in this
integration.

The **Decision** node in the `+` palette is the visual policy-layer adapter.
New nodes start as a domain-neutral **Custom decision** with a single `review`
port; they do not assume Atenxion Bank specialist routes. Double-click it to
choose an immutable evaluation template, fork it into a node-local
configuration, map safe `state.field.path` inputs, edit Choice/Noul/Score
questions, add or rename output handles, and define ordered route policies.
In Setup, builders can write unfiltered policy notes and use **Auto-generate /
refine with LLM**. The server-side OpenAI-compatible model (configured with
`OPENAI_API_KEY`, pinned to `gpt-6-luna`) returns validated typed
questions, mappings, and route rules; the key never reaches the browser. The
**Test Decision** tab
sends sample state to the live Jev API and shows typed answers, confidence,
matched rules, and the emitted route. Draft graph configuration is persisted in
browser localStorage; no API key is stored in the browser. The bank-chain graph
uses these concrete Atenxion QA gates:

`input guardrails → intent routing → specialist → tool response validation → answer validation`

The decision node does not replace an Agent or Action node. Jev supplies typed
judgements; ADK2 continues to own tool calls, retries, routing, side effects,
and human escalation. The shared executor is exposed through
`GET /api/jev/decision/templates` and `POST /api/jev/decision/run`, and the
question refiner is exposed through `POST /api/jev/decision/refine`. The
same contract is available to Python workflows through
`make_jev_decision_node(config)`. See
[`atenxion_bank_agent/README.md`](atenxion_bank_agent/README.md).

For input mapping, builders no longer need to type every state path from
memory. **Input data** can select the current user request, general workflow
state, a previous Agent's named output, or a previous Action/tool's named
output. An optional nested-field selector produces a safe canonical path such
as `state.products_info.answer` or
`state.validated_search_bank_policy.documents`. Only upstream nodes are shown,
so the mapping follows the actual graph rather than an unrelated global list.

The Atenxion Bank Action nodes are research adapters, not calls to production
accounts or services. The RAG Action is deliberately **not** LLM-ranked: code
creates a fast local shortlist, then Jev evaluates each query–passage pair for
relevance, usable answer evidence, contradiction, and prompt injection. Code
sorts the typed probabilities and returns only canonical text from the local
knowledge-base files. It needs `TYPESAFE_API_KEY` and defaults to
`TYPESAFE_DEFAULT_MODEL=jev-latest`. Extraction and API-style actions remain
LLM-backed research simulators using the pinned `gpt-6-luna` model and
`OPENAI_API_KEY`. Every result includes `simulated: true`,
is written to both a stable named output key and `state.tool_result`, and can be
evaluated by a downstream Jev Decision node.

Run checks:

```bash
cd google-adk-2.0
UV_CACHE_DIR=/tmp/google-adk-uv-cache uv run pytest jev_research_suite jev_policy_workflow -q
cd custom_web_app/frontend && npm run build
```

## Long-horizon Jev controller

`long_horizon_jev_agent/` is the cost-control research workflow. It uses Jev
for repeated semantic checkpoints (continue/replan/complete, validate the
latest result, and admit durable memory) while ADK2 code enforces exact retry,
iteration, and tool-call budgets. This makes Jev a control-plane decision node,
not a replacement for Atenxion agents or tools.

```bash
cd google-adk-2.0
set -a; source ../jev_research/.env; set +a
uv run adk web long_horizon_jev_agent
```

For the visual graph, run the custom backend/frontend above, select **Long-horizon
Jev controller**, click **Load ADK2 graph**, then **Auto arrange**. See
[`long_horizon_jev_agent/README.md`](long_horizon_jev_agent/README.md) for the
happy path, retry, injection, stall, and tight-budget prompts.

## Test Agent chat

The research canvas includes an Atenxion-style **Test Agent** drawer. It runs
the backend chain selected in the canvas toolbar through ADK2's `Runner`, keeps
multi-turn state in SQLite, and shows both the execution trace and Jev routes.

The chat executes the loaded Python agent package. Browser-local graph edits
are intentionally not presented as executable until a canvas-to-ADK2 compiler
is added.

Required credentials depend on the selected chain:

- `TYPESAFE_API_KEY` for Jev Decision nodes.
- `OPENAI_API_KEY` for the Atenxion Bank specialist agents (default model is
  configured through `ATENXION_SPECIALIST_MODEL`).

The long-horizon controller uses Jev plus deterministic FunctionNodes and can
be tested with only `TYPESAFE_API_KEY`.

## Simplified classifier comparison

`simple_decision_demo/` is the small teaching workflow for comparing ADK 2.14
native classifier routing with ordinary code routing. All four chains perform
the same task: route a support request to `billing_handler` or
`technical_handler`.

The classifier variants use exactly one `ClassifierNode` and differ only in
their live `BaseClassifier` implementation:

- `simple_classifier_jev` — `TypesafeClassifier()`
- `simple_classifier_gemini` — `LlmClassifier(model=...)`
- `simple_classifier_openai` — `OpenAIDecisionsClassifier(...)`

`simple_router_baseline` has no classifier node. It mirrors Atenxion's current
Intent Router Agent pattern: one root `Agent` owns transaction-query,
transaction-executor, product-info, and general-support specialist
`sub_agents`, then transfers control according to the router instruction. This
is the fair comparison against the typed classifier route; it is not a
keyword-only toy baseline.

From `google-adk-2.0/`:

```bash
uv run python -m simple_decision_demo.run_demo --workflow classifier --provider jev
uv run python -m simple_decision_demo.run_demo --workflow classifier --provider gemini
uv run python -m simple_decision_demo.run_demo --workflow classifier --provider openai
uv run python -m simple_decision_demo.run_demo --workflow baseline
uv run adk web simple_decision_demo
```

The custom explorer's backend graph selector also exposes all four fixed
variants. Classifier runs require the corresponding live provider key; there is
no mock mode in this simplified demo.
