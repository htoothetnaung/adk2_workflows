# Native ADK 2.14 data flow: what is built in and what is ours

## Current contract

The server pins and now checks `google-adk==2.14.0` at startup. Chat execution uses `google.adk.runners.Runner`; loaded roots must be native ADK BaseAgent/BaseNode objects or an ADK App. Workflows use native graph validation/scheduling and route-tagged edges. The web canvas and provider configuration are application UI, not Google's built-in visual builder.

**The old input-source dropdown was custom application code.** It used `prepare()` to walk `input_path` through a state dictionary. It has been removed from `classifier_builder/core.py` and the classifier drawer. Compatibility fields remain only to reject old state/path configs explicitly; they cannot enable the removed mapper. Reload an older saved graph/draft rather than expecting its old path to work.

The unified full chain is now:

```text
START → ClassifierNode → selected specialist Agent
```

ADK supplies `node_input` from the preceding event output. ClassifierNode calls the adapter, emits one route, forwards its input unchanged and optionally saves its typed answer under `answer_key`. There is no input-source/path resolver in that chain. An isolated test still has a fixture-supply FunctionNode; this is a test harness, not a state-mapping engine.

## The actual direct-routing code

From `classifier_builder/core.py::build_chain`:

```python
native = ClassifierNode(
    name=config.name,
    classifier=classifier or make_classifier(config),
    question=config.question,
    answer_key=config.answer_key,
    timeout=config.timeout_seconds,
    **kwargs,  # Binary threshold only
)

# In a full chain:
edges = [("START", native)]
# targets maps each allowed answer to its specialist Agent.
edges.append((native, targets))
return Workflow(name="simple_classifier", edges=edges)
```

The factory is our provider adapter selection. Classification and graph routing are native ADK. Native ClassifierNode does **not** have `input_source`, `input_path`, arbitrary field-mapping or batched-question settings.

## Native named-state binding

ADK's FunctionNode can bind named parameters from session state, including typed coercion. The runnable example is `native_dataflow_example/agent.py`:

```python
from google.adk import Event, Workflow
from google.adk.workflow import FunctionNode
from pydantic import BaseModel

class Evidence(BaseModel):
    request: str
    passages: list[str]
    synthetic_fixture: bool = True

def synthetic_retrieval(node_input: str) -> Event:
    evidence = Evidence(request=node_input, passages=[
        "A settled duplicate charge requires dispute review.",
    ])
    return Event(
        output="Synthetic retrieval completed.",
        state={"retrieved_evidence": evidence.model_dump()},
    )

def use_saved_evidence(retrieved_evidence: Evidence) -> Evidence:
    return retrieved_evidence

bound_input = FunctionNode(
    name="native_state_parameter_binding",
    func=use_saved_evidence,
    parameter_binding="state",
)
```

ADK sees the parameter name `retrieved_evidence`, reads that state key and validates/coerces the dictionary into Evidence. The function returns the bound object, and ADK passes it onward. No `ctx.state` lookup, dot-path parser, eval or alias resolver is needed in this function. A missing required parameter fails inside ADK.

`parameter_binding="node_input"` is a separate native FunctionNode option: it binds named arguments from an incoming dictionary. The default `"state"` mode treats an explicitly named `node_input` parameter as the current incoming value. These are FunctionNode features, not properties to invent on ClassifierNode or Edge.

Selecting a nested field, combining multiple sources, fetching data or assembling multimodal Content remains explicit application logic. ADK cannot infer which facts your question requires. Prefer a typed upstream output with the required evidence already present.

## Where Python still belongs

- **Image intake:** application validation and Content assembly; native edge delivery and classifier routing. No generic state-path mapper.
- **Seven-pattern workbench:** source finding, cache eligibility, budgets and multi-question composition are functions; ADK runs/schedules them. Single Choice/Binary decisions use native ClassifierNode.
- **Voice:** timing/freshness and behaviour application remain code; the native graph owns transitions. The external voice transport is not a feature of ClassifierNode.
- **Recipes:** direct classify() batches return named answers, so a function combines them. This composition is explicitly application policy; native ClassifierNode cannot route several independent answers automatically.
- **Legacy Jev policy templates:** `jev_research_suite/decision.py::resolve_state` and its policy evaluator remain custom. They are now labelled as legacy custom mappings/policies, not native ClassifierNode facilities. Their graph wrappers still execute through ADK FunctionNodes. They were not silently rewritten or deleted because that would change existing policy semantics.
- **Standalone Jev evaluation buttons:** call evaluation APIs directly; these are not complete ADK agent chains. The UI now says so.

Thus **native execution does not mean zero application code**, and **a FunctionNode being native does not make the code inside it a built-in ADK policy**.

## Whole-repo root audit

Run this reproducible, offline import/type/graph check:

```bash
uv run python scripts/audit_native_adk.py
```

On November 4 it examined **51 root agent.py packages**, verifying **43 native roots**, with **8 not verified**. All the current decision-showcase roots, image intake, nine recipe wrappers and the new native-dataflow example verified. Network access is blocked during imports; no model inference or Docker/MCP operations are executed. This is not a complete branch/model-access test.

Unverified older examples:

- `code_executor_agent`: Docker dependency/constructor; not exercised by the offline audit.
- `test_agent`, `tool_node_agent`: MCP/credential-gated imports; not certified runnable.
- `customer_service_agent`, `two_parent_agents`: incomplete entry sketches with no exposed root in the inspected files.
- `migration_sample`: unfinished `Agent(...)` placeholders.
- `story_writer`: old App/Runner construction fails import.
- `supply_chain_agent`: import-time AttributeError in the current environment.

These are disclosed as exceptions, not silently counted as passes or repaired by inventing their intended behaviour. Production Atenxion remains unchanged.

## Inspect in the UI

1. Load **2 · Classifier chooses a specialist**. Its graph no longer contains a read-input mapper.
2. Click its classifier → **Input**. It explains native flow, not a selectable custom source.
3. Load **Native ADK · edge input + state binding**. Test the suggested question. The declared synthetic retrieval writes state, ADK binds the named parameter, ClassifierNode emits a Boolean route and the selected result function receives the same evidence.
4. Inspect `/api/runtime/native` for installed version and execution/input contract.

The new example's provider is server-owned through `NATIVE_DATAFLOW_PROVIDER=jev|gemini|openai` (default Jev). Switching providers needs its credentials and a server restart. The normal unified classifier still has its existing provider drawer.

## Verification

The focused regression suite completed with **173 passing tests** and the frontend build passed. New checks cover direct START-to-classifier wiring, unrelated state not leaking into input, native state parameter coercion, missing-state failure, unchanged downstream evidence, native True/False routing and root validation. These are offline contracts with test-only doubles, not accuracy or cost claims.

Live UI smoke tests also completed: the direct full chain used Jev and the selected real OpenAI specialist; the native state-binding example used the real OpenAI Decisions adapter and followed its True edge. No mock answers or guessed routes were substituted. The preview uses explicit OpenAI worker/provider settings only on its process, not changes to `.env`. One successful run is not an accuracy/latency benchmark.

Sources: installed ADK 2.14 implementations of `_classifier_node.py`, `_function_node.py`, `_graph.py` and native Runner, plus [official ClassifierNode documentation](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/classifier_node/index.md) and [official workflow data handling](https://adk.dev/graphs/data-handling/).
