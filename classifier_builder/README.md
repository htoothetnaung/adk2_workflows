# Unified native ClassifierNode builder — ADK 2.14.0

## What changed

Previously native classifier nodes rendered as generic graph cards and were excluded from the drawer-selection handler. They executed in Python, but had no editable classifier drawer. This was missing implementation, not intended UX.

The existing custom explorer now provides a distinct **Classifier** palette item and drawer. **Unified classifier · selectable provider** replaces the three provider-specific simple-demo choices in the toolbar. Existing Python folders remain for compatibility; nothing was deleted. The native ClassifierNode contract stays the same when the provider changes.

`START → native ClassifierNode → selected read-only specialist Agent`

The earlier configurable state-path mapper has been removed. Full-chain input now follows native ADK edges directly; only isolated tests have a fixture-supply FunctionNode. Old `input_source="state"` / non-null `input_path` configs fail validation and must be reloaded, not silently reinterpreted. For named state, see the runnable [native parameter-binding example](../native_dataflow_example/agent.py).

## Try it

See [every drawer setting explained](CONFIGURATION.md) for the plain-language field guide. The project and installed runtime use exactly ADK **2.14.0**.

1. Start/restart the existing backend (`uv run python -m custom_web_app.main`) from `google-adk-2.0`. Build the frontend (`npm --prefix custom_web_app/frontend run build`) and open http://127.0.0.1:8000/explorer/. The existing Vite development setup also works.
2. In **Workflow canvas**, select **Unified classifier · selectable provider**, then **Load graph**.
3. Click the classifier card once. Its drawer opens with Setup, Input and Test tabs.
4. Choose Jev, Gemini or OpenAI. Configure Choice or Binary for the native ClassifierNode; choose Score to call `classify()` inside a FunctionNode with an explicit level-to-route step.
5. Use **Test → Test classifier · real API** for an isolated native-node run. This uses draft settings immediately and does not invoke another Agent.
6. Use **Apply to loaded demo** to validate the config on the server and rebuild the small graph. The graph ports, provider and generated specialist branches match this applied config.
7. Close the drawer and use **Test Agent** to run that applied chain. The chat tells you which provider/model it is using. Changing the applied config starts a new chat identity.

Credentials stay in the server environment/root `.env`: `TYPESAFE_API_KEY` for Jev, `OPENAI_API_KEY` for OpenAI Decisions, and `GOOGLE_API_KEY`/configured Vertex credentials for Gemini. Presence is not proof of model entitlement or quota. Restart after changing keys.

**Full-chain specialist Agents are pinned to `openai/gpt-6-luna` and need the OpenAI key.** Isolated node tests need only the selected classifier's credentials. The specialists are genuine Agents without banking tools: they explain next steps and cannot execute refunds or access real customer accounts.

Apply recompiles this bounded demo scaffold, not arbitrary canvas topology or edited Agent instructions. It does not deploy to production Atenxion. Other loaded classifier nodes have a working draft configuration/test drawer; their existing Python chains are not silently rewritten. Load the unified demo to apply a whole-chain configuration.

## Exposed settings and what they mean

### Shared native-node controls

- Provider/model, node name, one reusable question and criteria.
- `Choice`: allowed label names become graph route ports; no confidence threshold pretending to be native Choice behaviour.
- `Binary`: `True`/`False` routes and the probability threshold for `True`.
- `Score`: the provider returns an expected numeric level and per-level probabilities. Native `ClassifierNode` cannot emit a numeric route, so the demo calls `BaseClassifier.classify()` inside an ADK `FunctionNode`, rounds the result to the nearest rubric level, then emits `level_N` for native Workflow routing. The full score answer is saved under `answer_key`.
- Optional `answer_key`: full typed answer stored in session state. The original input remains the node's downstream output.
- Node timeout; provider-specific HTTP timeouts where supported. The existing overall Agent chat timeout can impose a shorter limit.
- Native incoming `node_input`, supplied by the preceding Event.output. There is no source-path dropdown. ADK FunctionNode named-parameter state binding is demonstrated separately, not passed off as a ClassifierNode setting.

The research scaffold caps Choice at 30 identifier-style route labels to avoid creating an unbounded number of specialist Agents. Reserved scaffold node/state names are rejected. These are demo limits, not claimed provider API limits.

### Jev / TypesafeClassifier

Model alias/pinned Jev model, HTTP timeout and maximum attempts including the first. The node timeout bounds the entire operation, including retries. No temperature/reasoning-effort sliders are invented. The installed ADK 2.14 adapter accepts text/JSON, not image parts, even though the wider TypeSafe API has separate experimental image capabilities.

### Gemini / LlmClassifier

Gemini model ID, temperature, optional top-P and maximum output tokens. The native LlmClassifier owns its system instruction and generated JSON response schema. The drawer therefore does not expose editable response schemas or a conflicting system prompt. This is Gemini structured output through ADK, not a separate classifier service. Probabilities are model-reported; evaluate them before treating a threshold as a production guarantee.

### OpenAI / native ADK 2.14 classifier

Dedicated `/v1/decisions`, not Chat Completions dressed up as Decisions. The current documented model is `gpt-6-luna`, so that model field is locked. Common typed questions/input/timeout are exposed; chat temperature, arbitrary chat models and reasoning effort are not. The API's additional caching controls are not yet wired into this drawer/adapter, so the UI does not suggest otherwise.

Server-only configuration includes credentials, base URLs, proxies and deployment permissions. The API rejects browser-supplied API keys/base URLs and mismatched provider settings rather than silently ignoring them.

## Beyond intent routing and voice: useful multi-agent placements

These are suggested application patterns, not claims of measured gains. The drawer includes reusable question presets for the first five:

1. **RAG evidence sufficiency, before the answer Agent:** retrieval → Binary evidence gate → answer or fetch/review. Avoid paying a generative worker to answer before the required evidence exists.
2. **Handoff readiness, between two specialist Agents:** research Agent → Binary handoff check → writer or return for missing evidence. Check the handoff contract, not the user's intent again.
3. **Extraction verification and escalation:** small extraction Agent → Choice accept/retry/escalate → retain output, bounded correction, or review. Keep arithmetic/schema checks in code; use a semantic judgment for source support.
4. **Loop progress, after an action/worker step:** worker + latest observation → Choice continue/replan/stop → bounded ADK loop controller. Exact tool/iteration budgets remain code-owned.
5. **Durable memory admission, after a conversation:** candidate memory → Binary useful/stable/non-sensitive judgment → save or skip. Permissions, retention and actual storage remain deterministic application responsibilities.
6. **Citation/source checks before merging worker answers:** code verifies a quote exists; a classifier checks whether its context supports the claim. An aggregator receives verified claims or explicit review signals.
7. **Consensus/conflict checks after parallel workers:** compare outputs against shared evidence → agree/conflict/insufficient → merge, investigate or escalate. Agreement alone is not factual proof.
8. **Relevance/ranking before expensive workers:** evaluate candidate documents/tool results, then shortlist. Use batched `classify()` and FunctionNode composition for multiple scores; the drawer's Score option uses an explicit FunctionNode mapping to graph routes.

These nodes earn their place when typed signals are independently useful, repeatedly measured and easy to consume in code. If a single ordinary Agent already meets the same requirements simply and reliably, adding a decision call can be counterproductive. Keep the Agent baseline.

## Native boundaries kept explicit

- One ClassifierNode asks one Choice or Binary question and emits one route. The Score option explicitly calls `BaseClassifier.classify()` inside a FunctionNode and maps its number before native Workflow routing. Batch questions still require FunctionNode composition.
- Type-safe labels do not establish truth, authorization or safety. Provider errors/refusals do not become guessed routes or silent fallback providers.
- The Test tab accepts actual PNG/JPEG uploads only for OpenAI/Gemini. The separate **Image intake** scaffold also passes image content to real downstream Agents. Jev is text/JSON-only: its former experimental image bridge/checkbox has been removed, and backend checks reject Jev images and the old opt-in flag. See [image workflow walkthrough](../image_decision_demo/README.md).
- Configuration is applied per research run; the server does not overwrite Python source or save production builder schemas. Browser drafts use the existing localStorage/undo system.
- Native drawer metadata is hydrated for the three supported provider shapes. General arbitrary BaseLlm/custom third-party classifier configuration is outside this initial drawer's scope.

## Source review

- [ADK ClassifierNode](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/classifier_node/index.md) and [LlmClassifier](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/llm_classifier/index.md); installed 2.14.0 classes checked directly.
- [OpenAI Decisions guide](https://developers.openai.com/api/docs/guides/decisions) and [request controls](https://developers.openai.com/api/reference/resources/decisions/methods/create).
- [Gemini structured outputs](https://aistudio.google.com/docs/structured-output), fetched through Google's `ai.google.dev` documentation redirect.
- [TypeSafe API](https://docs.typesafe.ai/api/system-one), [Choice](https://docs.typesafe.ai/primitives/choice), [confidence](https://docs.typesafe.ai/confidence), [citation checks](https://docs.typesafe.ai/cookbooks/citation_check), and [extraction cascade](https://docs.typesafe.ai/cookbooks/sde_cascade).

The OpenAI Docs and TypeSafe skill guidance influenced the provider-specific controls, narrow questions, explicit input state and decision-versus-code split. Provider marketing latency/cost claims are not treated as measured results for Atenxion.

## Tests

```bash
uv run pytest classifier_builder -q
npm --prefix custom_web_app/frontend run build
```

Offline tests exercise real ADK graph execution with test-only classifiers, config validation, safe input mapping, Binary thresholds, answer_key, null answer keys, provider settings, API error behaviour, graph serialization and forwarding applied settings into full-chain execution. These doubles are never runtime provider options.

Validation in this implementation: **31 new builder tests passed; 92 combined regression tests passed; frontend production build passed.** Expected ADK experimental and upstream Pydantic deprecation warnings remain. Browser verification confirmed drawer opening, provider-specific controls, Apply rebuilding the graph, real Jev and Gemini LlmClassifier node tests, and a complete applied OpenAI Decisions → Gemini specialist Agent run. Single-run results establish connectivity, not comparative speed, cost or quality.
