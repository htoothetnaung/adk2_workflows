# Atenxion decision showcase: current presentation

The presentation has been restructured around **one problem per workflow**. Use the [current eight-demo sequence, native code examples, run instructions and reading order](presentation_workflows/README.md). The six new chains are implemented in `presentation_workflows/workflows.py`.

1. **Opinionated workflows:** enforce evidence-before-advice as a visible checkpoint.
2. **Avoid unnecessary generation:** reuse an eligible approved answer only if it fully covers the request.
3. **Invoice image usability:** unchanged.
4. **Browser research:** unchanged.
5. **Clarify before choosing:** separate ready, missing-detail and conflicting-evidence paths.
6. **Evidence sufficiency:** open a second batch only when needed; stop after two batches.
7. **Completion verification:** compare a proposed reply with the recorded tool result before delivery.
8. **Behavior regression checks:** batch three independent trace questions, then explain the exact flags.
9. **Customer tone Score:** choose a response style from the frustration expressed in a message.
10. **Verify extracted image fields:** independently compare the extracted reference, total and currency with the original image; identify specific fields needing review. See [the contrasting correct/wrong-total walkthrough](image_field_verification/README.md).

Each new graph offers contrasting synthetic evidence cases and all three existing classifier providers. Native ADK 2.14 executes nodes, binds input/state and routes edges. Exact cache eligibility and combining several audit answers remain explicit application rules in native FunctionNodes—not a claimed built-in policy engine. Normal Agent branches use the separately configured worker model.

In the UI: **select workflow → Load graph → choose case/provider → Apply workflow → Test Agent**. Open the questions/trace only after showing the problem and the contrasting branch. No runtime mock mode and no provider fallback are added. No model accuracy/cost/speed winner is assumed.

The prior tour below is retained as historical research context. Its old selector entries and demonstration ordering are superseded; the earlier source and APIs remain available outside the presentation menu.

---

# Historical showcase notes

## The one-sentence story

**The classifier makes a narrow judgment; ADK controls the branch; an ordinary Agent does the work.** This adds an optional decision building block. It is not a claim that Atenxion's existing Agent router or guardrails should be replaced.

## Start with these three demos, in this order

### 1. Existing approach: Agent chooses a specialist

Say: “Atenxion already does this. The Intent Router Agent reads the request and hands it to a specialist.”

Input: “Please investigate the duplicate charge on my card.”

`Customer request → Intent Router Agent → Transaction enquiries Agent → reply`

The other lanes handle transaction-action requests, product information and general support. This uses real native ADK Agents/sub-agent handoff, not keyword matching. The specialists have no bank tools: a reply is guidance, not an account lookup or completed refund.

### 2. Same job: classifier chooses a specialist

Say: “Now keep the request and specialist work the same. Change only how we obtain the routing decision.”

`Same request → one ClassifierNode → same specialist definition → reply`

The classifier supplies one typed Choice and its distribution. ADK follows its route and stores the full answer under `department_decision`. The drawer switches between native Jev `TypesafeClassifier`, native Gemini `LlmClassifier`, and native ADK 2.14 `OpenAIDecisionsClassifier` calling the dedicated Decisions endpoint. OpenAI image uploads use a separate, explicitly documented image extension because the native adapter currently accepts text/JSON only.

**The baseline and unified classifier now share the same specialist factory, instructions, descriptions and GPT-6 Luna model.** Runtime node names differ to fit each graph; the specialist job does not. The root Agent decides handoff in demo 1; one native ClassifierNode emits the route in demo 2. This is a more useful comparison than changing both the router and specialist prompts.

Be honest: an ordinary Agent can also produce structured output and drive code. This demo shows an explicit decision interface, provider interchangeability and inspectable state—not a capability Agents inherently lack. Neither approach has yet won a representative accuracy/cost/latency evaluation.

### 3. Beyond intent: is this invoice image usable?

Say: “The user already wants invoice intake. We are not classifying their intent again. We are checking whether the evidence is usable.”

`Image → readability decision → one specialist → intake result`

- Readable invoice → `extract` → extraction Agent reads the reference, final total and currency.
- Blurry invoice → `request_reupload` → guidance Agent asks for a clearer photo.
- Unrelated picture → `manual_review` → guidance Agent explains why intake should not proceed.

Use the three built-in synthetic images, not a long technical payload. The actual image reaches both the classifier and selected Agent; filenames/expected answers are not hidden model hints. A real provider produces the judgment. Only one specialist runs.

OpenAI/Gemini are the image options. Jev remains text/JSON-only in our application because its images are dreamer-ready. “Manual review” is **a guidance branch**, not a connected approval inbox. Extraction does not authenticate a document, authorize a payment or validate bank-account facts. Missing extracted fields remain flagged for review.

## What the audience should see immediately

The workflow selector groups these as **Start here · one decision at a time**. Each has an **Input → Decision → Agent work** explanation and a short takeaway above the canvas. The graph uses labels such as “Check invoice readability”, “Extract invoice fields” and “Ask for a clearer image”; executable IDs and route labels remain intact.

The **Atenxion fit & demo boundaries** disclosure explains the version gap, what is synthetic and what is not integrated. The three older complex examples are not the opening presentation. They remain available under advanced research rather than being deleted.

## Optional next examples

### Beyond routing: seven small experiments in one workbench

Select **4 · Seven decision innovations**, Load graph, choose a pattern/case/provider, Apply workflow, then Test Agent. This adds candidate selection, approved-answer reuse, material-change invalidation, context selection, bounded stopping, tool-outcome verification and interaction behaviours. All three existing classifier adapters are selectable. The chat shows actual classifier-call counts, typed answers, Agent steps and work performed; it does not invent cost savings. Optional screenshots are limited to OpenAI/Gemini outcome checks. See [the short workbench walkthrough](decision_innovation_lab/README.md).

### Voice: what should we do while a lookup runs?

`Transcript + pending lookup state → code checks timing/speech → decision → optional voice guidance`

The lookup supplies facts. The decision chooses a small behaviour such as a useful progress update, empathy, clarification or silence. Code owns freshness, duplicate prevention and not interrupting the caller. GPT-Live produces speech; the classifier does not synthesize audio or play a selected filler clip.

Start with typed inspection, no microphone. Then compare an ordinary ADK Agent baseline and the Live-only baseline. Microphone testing needs separate OpenAI Live access. This is an isolated research transport, not a patch to Atenxion's production voice implementation or proof of better naturalness. See [voice walkthrough](voice_decision_demo/README.md).

### Advanced: check sources before answering

`Synthetic retrieved passages → batched classify() → code filters → one answerability ClassifierNode → answer/review Agent`

Useful after retrieval, not for user intent. Independent per-passage questions are batched; one final node emits a route. The current fixture is fixed and does not query production RAG.

### Advanced: stop reading when enough evidence exists

`Document batch → sufficient? → answer Agent OR next bounded batch`

Demonstrates a stop condition in a bounded research workflow. It has up to three batches, not an unlimited autonomous loop. Choosing the fixed fixture starts real inference; it does not guarantee the model will stop at the expected batch.

### Advanced: investigate recurring run failures

`Synthetic completed-run records → batched judgments → recurring defect? → investigation Agent OR finish`

Shows decisions after execution for quality analysis. This is not a production telemetry subscription or an automatic remediation system. The advanced recipe entries now appear in the workflow selector with readable names and their provider.

## Alignment with the actual backend: verified boundaries

The production repo was inspected **read-only**. No production files, package pins, database collections, tool credentials, approval workers or voice deployments were changed.

1. **Versions differ.** Research `pyproject.toml` pins `google-adk[extensions,mcp]==2.14.0`, and its installed runtime is 2.14.0. Atenxion's current `pyproject.toml` pins `google-adk[mcp]==2.8.0`, Python 3.13 and explicit dependency overrides. A tested upgrade is a separate prerequisite for porting this 2.14 implementation. We did not upgrade the production repo silently. `/api/showcase` reads the adjacent manifests and installed research version; if the production repo is absent, it reports the pin as unavailable rather than assuming compatibility.
2. **Same architectural building blocks, different compiler integration.** Atenxion's `app/runtime/agent_chain/agent_generator.py` builds ADK Workflows, Agent/action contracts, branches and runtime names. Our demos use native ADK Agents, Workflows, FunctionNodes, session state and edges. Atenxion's `app/workflows/models.py::AgentChainNodeType` has no classifier node type; the research Python graph is not a JSON workflow that the existing compiler already accepts. The screenshot-like Agent baseline illustrates the handoff pattern, not every production action-contract/resume detail.
3. **State is the integration seam.** Existing Agent outputs and classifier answers both need unique keys and explicit input mappings. Preserve the original evidence, full typed answer and chosen route separately. Atenxion already validates output-key uniqueness and uses state for execution; a production classifier integration should reuse those rules, not invent a parallel state store.
4. **Model resolution stays server-owned.** Atenxion's `app/runtime/model_resolver.py` resolves Gemini or LiteLLM-backed models, including registered custom models. Research uses environment-owned models and keys, not Mongo model registry lookups. The shared baseline/classifier specialist model supports an explicit `openai/*` LiteLLM selection, but does not copy production model configuration or schema-fallback behaviour.
5. **Image handoffs need actual changes.** The ordinary message in `app/runtime/agent_chain/agent_service.py` JSON-serializes input into a text Part; `base_agent.py::_event_value` converts Content into text. These inspected paths are not equivalent to our image scaffold's preserved multimodal Content. A classifier card alone will not fix them. Production needs authenticated artifact references, media-preserving handoffs, ownership/retention checks and redacted telemetry.
6. **Persistence/resume are not equivalent.** Research text chat uses its existing SQLite path; image runs are ephemeral in-memory sessions. Atenxion has Mongo/Postgres session services and approval/resume handling. No persistence/resume/multi-tenant parity is claimed by these smoke tests.
7. **Tools, authorization and approvals remain code/platform-owned.** A semantic decision is not permission to execute a refund or skip human approval. Our branch names and “review” replies do not invoke Atenxion's production tool registry or human-approval workers. Production integration must preserve action contracts, cancellation, idempotency, timeout/error and tracing semantics.

## How to run the presentation

From `google-adk-2.0`:

```bash
uv sync --locked --group dev
npm --prefix custom_web_app/frontend ci
npm --prefix custom_web_app/frontend run build
uv run python -m custom_web_app.main
```

Open http://127.0.0.1:8000/explorer/. Choose demo 1 and **Load graph**; then demo 2 with the same request; then demo 3 with the three images. In demo 2/3, Apply drawer changes before Test Agent. Changing only a draft and clicking Test classifier tests that node in isolation.

Research answer-generation Agents are pinned to `openai/gpt-6-luna`; the browser does not offer other OpenAI model choices. OpenAI Decisions uses `gpt-6-luna`; Jev and Gemini remain available as distinct decision providers. Restart the backend after changing `.env`. No provider fallback or location bypass is implemented.

Do not start the presentation with credentials setup, JSON traces, the nine-provider recipe matrix or the multi-signal control plane. Show one concrete input, one selected path and one result first. Open the drawer/trace after the audience understands the job.

## What was delivered for decision APIs

- A common validated classifier configuration and provider-specific adapters behind one native ClassifierNode drawer.
- Real endpoints only in runtime; test-only doubles for regression contracts.
- A fairer Agent-versus-classifier routing comparison with shared specialist definitions and no banking side effects.
- A small image-readiness workflow using OpenAI/Gemini; Jev image requests rejected in UI and backend.
- Independent batched classify() and single-node routing patterns in voice/advanced recipe examples, with their differences explicit.
- Readable graph labels, numbered beginner demos, short workflow explanations, production-version visibility and this presenter guide.

The OpenAI Docs and TypeSafe guidance influenced the explicit typed-decision-versus-Agent-work boundary and narrow evidence-based questions. The backend inspection determined the compatibility disclosures. These changes are research-only; no speed, cost, accuracy or naturalness superiority is asserted.

## Validation of this simplification

- **124 combined regression tests passed**, including eight new showcase cases covering manifest/runtime version reporting, identical specialist definitions, safe labels that preserve runtime IDs/routes/details, story boundaries, explicit LiteLLM model selection and the catalog endpoint.
- Frontend TypeScript and production build passed; dependency lock validation and diff whitespace checks passed. Expected upstream ADK experimental and Pydantic deprecation warnings remain.
- Browser verification confirmed the numbered/advanced selector groups, visible research 2.14.0 versus Atenxion 2.8.0 pin, readable node labels, fixed-fixture disclosures and complete image graph framing. The minimap is hidden on the three beginner graphs so it does not cover their result nodes. Graph framing waits for node measurement rather than fitting stale dimensions.
- These checks do not execute the production compiler or approval workers and do not establish model accuracy or a new latency/cost benchmark. No new billable model inference was needed for the presentation/layout changes.
- [Screenshot of the simplified image showcase](showcase-overview.png).

## Honest adoption question

Can this optional building block reduce custom prompt/parsing/plumbing or improve a measured task enough to justify its configuration, extra calls and new failure modes? Compare against a competent ordinary Agent, including its structured-output capabilities. Evaluate labeled task outcomes, p50/p95 whole-chain latency, actual billing, failure recovery and privacy controls before adopting it.
