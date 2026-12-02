# Eight problems, eight ADK workflows

Each of these eight chains now lives in its own independent Python file. Every
file contains its evidence cases, questions, provider setup, application rules,
native ADK graph, and direct runner. A workflow does not import another demo,
`catalog.py`, `config.py`, `service.py`, or the old `workflows.py` selector.
The canvas also retains the unchanged invoice image and browser research demos.

## Individual workflow files

- **1 — Opinionated workflows:** [opinionated.py](opinionated.py)
- **2 — Avoid unnecessary generation:** [efficiency.py](efficiency.py)
- **5 — Clarify before choosing:** [uncertainty.py](uncertainty.py)
- **6 — Answer with enough evidence:** [evidence.py](evidence.py)
- **7 — Verify completion claims:** [verification.py](verification.py)
- **8 — Find behavior regressions:** [regression.py](regression.py)
- **9 — Adapt customer reply tone:** [customer_tone_score.py](customer_tone_score.py)
- **11 — Safe capability and argument routing:** [capability_dispatch.py](capability_dispatch.py)

Inside any file, read the question definitions and Agent instructions, local
settings, and `build_workflow()`. The builder groups action functions, explicit
ADK node construction, and graph edges into separate blocks. `CASES` and the
embedded policy/lookup records appear at the bottom, after the runnable logic.
All imports are grouped at the top of every Python file in this package.
`WorkflowConfig` supplies local defaults, `make_classifier()` creates a native
ADK provider, and `run_demo()` executes that graph through ADK Runner. Small
helpers are intentionally repeated so a file can be copied and run independently.
Installed ADK/provider packages and credentials are still required.

`workflows.py` is now only a compatibility selector for the existing canvas.
It selects a module and delegates to that module's `build_workflow()`; no demo
depends on the selector. The canvas catalog re-exports cases and question
definitions from their owning workflow files, so inspection matches execution.

## Run one workflow directly

From `google-adk-2.0`:

```bash
uv run python -m presentation_workflows.efficiency --case reuse --provider openai
uv run python -m presentation_workflows.capability_dispatch --case transaction_status --provider jev
uv run python presentation_workflows/verification.py --case contradicted --provider openai
uv run python -m presentation_workflows.evidence --help
```

These commands use real endpoints and print the final report. The CLI loads
`.env` through python-dotenv; exported environment variables take precedence.
Each copied file can run outside the repository with the same installed
dependencies and environment variables. The tone demo remains OpenAI-only.

For a concrete reading example, open `efficiency.py`: `ANSWER_REUSE_QUESTION`
defines what is judged, `eligibility()` checks scope/approval/expiry, the node
block constructs the native ClassifierNode, and `edges` connects reuse versus
fresh-answer branches. No inference happens merely by importing this file.

## Run

From `google-adk-2.0`:

```bash
uv sync --locked --group dev --group browser
npm --prefix custom_web_app/frontend ci
npm --prefix custom_web_app/frontend run build
ADK_PORT=8031 uv run python -m custom_web_app.main
```

Open <http://127.0.0.1:8031/explorer/>. The server loads this repository's `.env`; restart it after changing credentials. Choose a backend workflow, **Load graph**, choose a case/provider, **Apply workflow**, then **Test Agent** and the suggested run button. Change the evidence case and repeat to show another branch. A chat message starts the selected fixed case; it is not used in place of that case's evidence.

Most problem-led workflows default to OpenAI Decisions; capability dispatch defaults to Jev, and tone scoring is pinned to OpenAI Decisions. Generative answer Agents are pinned to `openai/gpt-6-luna`. The canvas does not expose other worker model choices. OpenAI Decisions and an OpenAI Agent can share `OPENAI_API_KEY`; Jev uses `TYPESAFE_API_KEY`; Gemini `LlmClassifier` uses `GOOGLE_API_KEY` or supported Vertex credentials. A present key does not prove model access. No provider fallback is performed.

The problem cards include a plain-language example of what each fixed case demonstrates. A workflow error identifies whether the classifier or downstream Agent worker failed. This matters because a successful decision call does not imply the selected Agent model is available.

## Presentation sequence

1. **Opinionated workflows:** start with the full-policy + matching-settled-transactions case. A local synthetic policy document is sent in full alongside the user request and transaction observation; the classifier judges whether the policy supports a bounded process explanation. Compare OpenAI Decisions, Gemini `LlmClassifier`, and Jev on the same case, then try the pending-authorization and unrelated-account-fee cases to see whether the document's distinctions matter. Finish with the missing-policy case, where the gate should block advice. This probes long-context policy application; it is not a benchmark or a claim of provider quality.
2. **Avoid unnecessary generation:** show a fully matching approved answer. One semantic check allows exact-copy reuse without an answering Agent. Show partial coverage to require fresh generation. Show wrong tenant to reject reuse in code before any classifier call. The example can demonstrate a skipped generation step; it does not prove net financial savings.
3. **Invoice image:** existing workflow, unchanged.
4. **Browser research:** existing workflow and benchmark, unchanged.
5. **Clarify before choosing:** identified transaction / ambiguous transaction / conflicting policies produce investigate / clarify / review branches. This is a process-readiness decision, not another specialist-intent router. Native Choice has no probability-threshold feature; these are explicit evidence categories.
6. **Answer only with enough evidence:** a first batch may be enough. Otherwise a second and final batch is opened. Still missing documents? The Agent requests authoritative evidence instead of guessing. Unopened batches are not supplied to the classifier or answering Agent.
7. **Verify completion claims:** compare the same proposed successful-download reply against successful, failed and unfinished tool results. Only a supported claim is copied to delivery. A failed result produces a clearly labelled correction draft, not an executed retry or a reverified answer.
8. **Find behavior regressions:** three named independent judgments audit a recorded trace in one classify call. The deterministic policy flags violations **and insufficient evidence**. An investigation Agent explains the flagged steps. A clean audit only means no flags on the selected checks, not overall correctness.
9. **Adapt support tone with Score:** a single Score question rates expressed frustration in a synthetic customer message. A FunctionNode calls `BaseClassifier.classify()`, keeps the typed score/distribution, and maps the nearest rubric level to a tone-specific Agent. This is a wording cue only—not a reliable reading of emotion, and never a service-priority or eligibility signal. The demo uses OpenAI Decisions + GPT-6 Luna for both decision and response generation.
10. **Choose a safe capability + typed arguments:** a single batched `classify()` call asks six independent closed-set questions: operation scope, capability, and four arguments (`transaction_ref`, `policy_topic`, `product_code`, `view`). A deterministic FunctionNode verifies that the selected arguments fit the capability before an ADK graph edge reaches a fixed read-only handler. Missing/mismatched arguments clarify; unsupported or write requests are rejected. This is not specialist-agent routing, and no generative Agent or production tool runs. Jev is the default provider; Gemini and OpenAI can be selected to compare the same questions.

### Long policy context in scenario 1

`opinionated.py` embeds the complete synthetic mock card-dispute document so it
does not depend on a fixture loader. `fixtures/policy.txt` remains a readable
reference copy. The complete text is included in `applicable_policy` for the
`ready`, `pending`, and `wrong_scope` cases. The upstream FunctionNode serializes
the request, transaction observation and policy into one node output; the native
ClassifierNode receives it unchanged. No chunking, retrieval or summary occurs.
The UI and result report measured character counts, not guessed token counts.

The cases contrast matching settled card purchases, a pending authorization, an unrelated account fee, and missing policy. This makes the demo more informative than checking only whether a policy field exists. The classifier still returns one typed binary judgment and ADK routes from it; the model does not calculate deadlines, authenticate the document, decide actual eligibility, or perform a bank action. Treat provider responses as observations to collect and evaluate on labeled runs—not as a one-run accuracy claim. The file is mock policy text and is not suitable for real customer use.

The offline regression matrix runs all four cases through the real ADK graph: `ready` is the supported/pass branch; `pending`, `wrong_scope`, and `missing` are fail/hold branches. It verifies the complete policy is sent where applicable and that each route reaches the intended Agent. Run it with `uv run pytest -q presentation_workflows/test_workflows.py -k opinionated`. These tests inject a test-only typed answer to exercise graph behavior deterministically; they do **not** call OpenAI, Gemini, or Jev and do not establish that a live provider interprets the policy correctly. Use the UI with a configured live provider to collect those judgments separately.

Business evidence, cache contents, retrieval batches and tool traces are synthetic. Runtime decisions and Agent replies use real endpoints. Case IDs/labels and expected branch answers are not secretly supplied to the classifier.

## Read the implementation

Use [CODE_READING_ORDER.md](CODE_READING_ORDER.md) for the current canvas demo
numbers, a beginner-to-advanced reading sequence, and the UI/provider call path.
Open the individual workflow file listed above. Its `build_workflow()` constructs
one graph, with its questions and rules in that same file. Image and browser
workflows continue to live in their existing packages.

## What is native versus application-owned

Native ADK 2.14.0 provides `Workflow`, `Agent`, `FunctionNode`, `ClassifierNode`, `Choice`, `Binary`, `Score`, `Runner`, `Event`, state persistence within a run, named parameter binding, conditional edge selection and node execution. We add no scheduler, graph interpreter, route parser or configurable input-source mapper.

Application code still must define the question, evidence, exact cache eligibility rules, and how multiple audit answers combine. A FunctionNode is the native place for this logic; calling that policy “built in” would be misleading. OpenAI now uses ADK 2.14's native `OpenAIDecisionsClassifier`, alongside native Jev and Gemini classifiers. A transparent existing observer records calls; it does not route or orchestrate. Required batched checks explicitly reject `RefusalAnswer` so a refused check cannot silently become a passing signal.

### Single-question graph branch

```python
from google.adk import Workflow
from google.adk.labs.classifiers import Binary, ClassifierNode, LlmClassifier

gate = ClassifierNode(
    name="enforce_evidence_before_advice",
    classifier=LlmClassifier(model="gemini-3.5-flash"),
    question=Binary(instructions="Are both the transaction status and applicable policy recorded?"),
    threshold=0.8,
    answer_key="investigation_standard",
)
workflow = Workflow(name="example", edges=[
    ("START", evidence_source),
    (evidence_source, gate),
    (gate, {True: explanation_agent, False: missing_evidence_agent}),
])
```

This abbreviated example assumes the named source/Agent nodes already exist. `answer_key` stores the full typed answer in session state; it is not the input source or route target. The gate forwards its received evidence unchanged to the chosen edge. See `opinionated.py::build_workflow` for the complete runnable graph.

### Several independent questions about one trace

```python
from google.adk import Event
from google.adk.workflow import FunctionNode

async def audit(node_input: str):
    response = await classifier.classify(input=node_input, questions=questions)
    judgments = {key: answer.model_dump(mode="json")
                 for key, answer in response.answers.items()}
    return Event(output=judgments, state={"trace_judgments": judgments})

audit_node = FunctionNode(name="audit", func=audit, parameter_binding="state")
```

In native **state** binding mode, the specially named `node_input` parameter receives the preceding edge's output intact. Other named parameters bind from state. In **node_input** binding mode, named parameters normally bind from keys in the input dictionary—not automatically from an entire input string. The runnable regression workflow then connects a separate native FunctionNode policy to conditional graph edges. It is not a multi-question ClassifierNode.

### Capability selection with typed arguments

```python
async def classify_capability(node_input: str):
    response = await classifier.classify(input=node_input, questions={
        item["name"]: Choice(instructions=item["instructions"], criteria=item["criteria"])
        for item in CAPABILITY_QUESTIONS
    })
    judgments = {name: answer.model_dump(mode="json") for name, answer in response.answers.items()}
    return Event(output=judgments, state={"capability_decisions": judgments})

def validate_capability(ctx: Context):
    judgments = ctx.state["capability_decisions"]
    route, validation, arguments = validate_decision(judgments)
    return Event(output={"validation": validation, "arguments": arguments}, route=route, state={
        "capability_dispatch": {"arguments": arguments, "validation": validation},
    })

decision = FunctionNode(name="classify_capability_and_typed_arguments",
                        func=classify_capability, parameter_binding="state")
validate = FunctionNode(name="validate_capability_and_argument_schema",
                        func=validate_capability, parameter_binding="state")
workflow = Workflow(name="capability_dispatch", edges=[
    ("START", prepare), (prepare, decision), (decision, validate),
    (validate, {"transaction_lookup": read_transaction,
                "policy_lookup": read_policy,
                "product_lookup": read_product,
                "clarify": ask_for_missing_arguments,
                "unsupported": reject_request}),
])
```

The complete implementation is `capability_dispatch.py::build_workflow`. It sends the request and allowed values to the classifier, then checks answer types, label membership, and capability/argument compatibility. The handlers read only synthetic in-memory records. No model output becomes a function name or executable code; only fixed graph branches can run.

## Reading order

1. `catalog.py`: problem → case evidence → audience takeaway. No inference here.
2. `config.py`: validated provider/model/case/timeout; thresholds only affect Binary gates.
3. `efficiency.py`: read `build_workflow()` and its `edges` list together. Then compare `opinionated.py`, `evidence.py`, and the batched `regression.py` graph. Each file is independent.
4. `make_classifier()` in the selected file constructs providers for direct runs. The canvas supplies the same native provider types through `classifier_builder/core.py::make_classifier`; `workflows.py` only selects the independent builder.
5. `service.py`: one real native Runner invocation, per-run in-memory session, partial trace, failure handling, observed counts. No USD cost is invented.
6. `api.py` and `custom_web_app/routes.py`: graph compile/catalog and chat dispatch. The graph shown is serialized from the same builder executed by the Runner.
7. `ProblemWorkflowControls.tsx` and `AgentChatDrawer.tsx`: configure → compile → run → inspect typed answers and trace.

## Compatibility and limits

Research is pinned to ADK **2.14.0**. Adjacent Atenxion currently pins **2.8.0**, uses native Workflow construction and output-key validation, and does not yet gain a production classifier node/compiler integration from this research change. No production code, migration, database or approval service is changed. These text demos have fresh ephemeral sessions, not production conversational/persistence parity. Only the pre-existing image and browser demos handle their respective media.

Probabilities are provider outputs, not interchangeable calibrated guarantees. These demos show inspectability and possible workload reduction, not proof that a discriminative model is more accurate, cheaper or faster than a well-designed LLM. Model-quality/cost/latency comparisons still need representative labeled evaluation.

## Validation

```bash
uv run pytest -q presentation_workflows classifier_builder image_decision_demo browser_decision_benchmark custom_web_app decision_innovation_lab
npm --prefix custom_web_app/frontend run build
```

Tests inject test-only classifier/LLM implementations while executing the actual ADK graph. There is no mock mode exposed in the UI or runtime API. Tests verify all provider graphs, all process branches, exact-copy reuse, tenant filtering, bounded retrieval/state binding, batched questions, and partial provider failure without fallback.

Single-file refactor validation (2026-11-17): **71 tests passed** across
`presentation_workflows/test_workflows.py`, `presentation_workflows/test_standalone.py`,
and `custom_web_app/test_showcase.py`. The standalone test copies all eight files
to a temporary directory, starts isolated Python, blocks imports of research
packages, and executes every copied file through its own native ADK Runner. It
also checks each copied file's CLI help. These are offline wiring tests with
injected test providers; no paid endpoint was called for this refactor.

Readability cleanup validation (2026-11-17): **81 tests passed** across the
presentation package, showcase integration and pinned native runtime. Added
checks enforce top-of-file imports and verify that every canvas selection calls
the corresponding independent module's builder. Existing route, evidence,
batching, error-handling and copied-file execution checks still pass. Ruff
formatting, import sorting and error/unused-import checks also pass. This cleanup
did not run paid inference or change provider/model choices.

Restructure validation (2026-11-05): **38 new tests passed**. The combined targeted suite passed **196 tests** when deselecting exactly one pre-existing stale assertion: `classifier_builder/test_builder.py::test_unsupported_config_rejected[changes15]` expects Score configuration to be rejected, while the existing builder accepts Score via a FunctionNode. The unrestricted combined run therefore has that one failure; it was not silently changed here. TypeScript/production build and whitespace checks passed. Browser inspection verified the eight-item selector, real graph loading, case Apply gating, Test Agent configuration, graph framing, preserved invoice/browser graph loading, and saved-config reload. No paid/live inference was performed during this restructuring, so provider access and model accuracy are not certified by these tests.

During the initial restructuring, SHA-256 comparison confirmed that the invoice and browser demo files were byte-for-byte unchanged. Follow-up reliability work changed only the invoice demo's worker-model default and its tests/documentation; its graph, classifier and branch behavior stayed the same. `browser_decision_benchmark` and its browser-specific frontend files remain unchanged. Production Atenxion files were read only.

Follow-up validation (2026-11-05): the six presentation workflows passed **40 focused tests**; the preserved image workflow passed with them, for **66 tests total**. The frontend production build and `git diff --check` passed. Live OpenAI Decisions + OpenAI Agent runs completed all six problem workflows; Jev + OpenAI Agent also completed. Gemini `LlmClassifier` is selectable, but this environment's Google API rejects requests because its current location is unsupported; the error now says so, with no fallback. The preserved invoice demo completed end to end using the configured OpenAI vision model. The preserved browser workflow completed a public Books to Scrape task: 100% required-field accuracy on this single example; its estimated API cost was $0.001752. This is a smoke test, not a benchmark or a provider quality claim.

Capability-dispatch follow-up: offline tests execute the ADK graph with a test-only classifier and check each fixed route, batched question set, missing/mismatched argument rejection, and the no-write boundary. These tests do not call paid endpoints or establish real-provider accuracy, latency, or cost. The UI defaults this workflow to Jev, but selecting OpenAI or Gemini sends the same request/questions to that real provider. TypeSafe's cookbook demonstrates mapping natural-language requests to ordinary functions using closed-set argument judgments; treat its reported performance as a hypothesis to measure against Atenxion traces, not as a prediction for this stack.

![Problem-led presentation canvas](canvas-proof.png)
