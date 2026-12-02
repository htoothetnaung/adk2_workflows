# Image decisions inside a real ADK 2.14.0 agent chain

## The simplest way to understand this demo

The graph builder, image upload/trace helpers, and image-provider policy live
inside this demo package. The separate extracted-field verifier has its own
graph, model setup, and upload helpers; it does not import this intake graph.
Both packages still use the repository's shared ADK/provider libraries and make
real calls to the selected external model endpoint.

The classifier does **not** extract an invoice or replace every Agent. It answers one reusable question: **Is this visual evidence ready for invoice extraction?** ADK uses that typed answer to select the next real Agent.

```text
Upload PNG/JPEG → validate image → native ClassifierNode
                                     ├─ extract          → invoice extraction Agent
                                     ├─ request_reupload → re-upload guidance Agent
                                     └─ manual_review    → review guidance Agent
                                                          ↓
                                                    intake report
```

Only one specialist runs per request. The classifier and that specialist receive the same validated image content. This is a branched multi-agent workflow, not three agents being called for every upload. The review Agent explains what needs review; it does not contact a human or create a production review ticket.

This is a **visual evidence-readiness gate**, not another user-intent router. The narrow question is written once in the template; each run supplies the user's request and actual image parts automatically. Users do not describe pixels or manually populate decision state. Authors still own the criteria, input contract and error policy—just as they own an Agent's instructions.

## What each provider actually does

- **OpenAI Decisions:** `OpenAIImageDecisionsClassifier` extends ADK 2.14's native OpenAI classifier with image encoding for the dedicated `/v1/decisions` endpoint, currently `gpt-6-luna`. The endpoint supports images; the shipped native adapter accepts text/JSON only. The extension reuses ADK's pinned question/answer validation; see [upgrade notes](../ADK_2_14_UPGRADE.md).
- **Gemini:** native ADK `LlmClassifier` sends multimodal `google.genai.types.Content` to a vision-capable Gemini model using generated structured output. “Gemini classifier” here is an ADK wrapper around model inference, not a separate Google decision service.
- **TypeSafe Jev:** TypeSafe's image capability is **dreamer-ready, not production-ready**, and ADK 2.14's native `TypesafeClassifier` rejects image parts. At the user's request Jev images are now **disabled**: the experimental image bridge/checkbox was removed. Jev remains available in text/JSON classifier workflows. Backend tests, graph compilation and full image runs reject Jev, including old saved opt-in configs. No Box questions are exposed.

OpenAI and Gemini feed the same **native ADK `ClassifierNode`** and route labels for images. All three providers remain selectable for text/JSON in the unified classifier demo. `answer_key="image_gate_answer"` stores the full typed gate answer in state for the report; it does not store extracted invoice fields. The node asks one Choice question and emits one route. Batched `classify()` remains a separate FunctionNode pattern, not a hidden feature of this node.

Official sources reviewed November 3, 2026: [OpenAI Decisions](https://developers.openai.com/api/docs/guides/decisions), [Gemini image understanding](https://aistudio.google.com/docs/image-understanding), [TypeSafe image contract and readiness](https://docs.typesafe.ai/images), [TypeSafe Python SDK](https://docs.typesafe.ai/sdk/python), [ADK ClassifierNode](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/classifier_node/index.md), [ADK LlmClassifier](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/llm_classifier/index.md).

## Start and test in the existing UI

From `google-adk-2.0`:

```bash
uv sync --locked --group dev
npm --prefix custom_web_app/frontend ci
npm --prefix custom_web_app/frontend run build
uv run python -m custom_web_app.main
```

Open http://127.0.0.1:8000/explorer/.

1. Choose **Image intake · visual gate + specialist agents** → **Load graph**.
2. Click `visual_document_gate`. Choose OpenAI or Gemini in the existing classifier drawer. Keep Choice routes `extract`, `request_reupload`, `manual_review`; you may edit their criteria.
3. Jev is disabled in the image-workflow selector. In the unified text demo Jev remains available, but its Test tab has no upload or image-fixture controls. If an old saved canvas still selects experimental Jev for images, use **Load graph** to reset it, or select OpenAI/Gemini and Apply.
4. To test only the gate: open the drawer's **Test** tab, attach an image or select a synthetic fixture, and run **Test classifier · real API**. Draft settings apply to this isolated test immediately; no specialist is invoked.
5. To test the chain: **Apply to loaded demo**, close the drawer, then **Test Agent**. Attach/select an image in this chat too—the isolated test does not automatically share its upload with the chat.
6. Run the suggested message. Inspect the typed ClassifierNode answer and execution trace, and see which specialist ran.
7. Repeat with a readable invoice, an unreadable invoice and a non-document image. Expected routes are respectively `extract`, `request_reupload`, `manual_review`; these are evaluation expectations, not hardcoded model outputs.

The built-in readable invoice visibly contains `INV-DEMO-104` and `FINAL TOTAL: SGD 123.45`. Its blurred counterpart deliberately obscures those fields. Synthetic image generation supplies test **data**, not mocked model judgments. Filename, fixture ID, expected route and ground-truth fields are never separately sent as hidden text hints.

### Keys and the downstream vision Agent

Put only the keys you need in the repo's server-side `.env`:

```dotenv
OPENAI_API_KEY=...
GOOGLE_API_KEY=...
# The image-reading Agent is pinned to openai/gpt-6-luna.
IMAGE_DEMO_AGENT_TIMEOUT=60
```

The full chain needs credentials for **both** the selected classifier and the specialist Agent. The specialist is an ordinary generative ADK Agent, not another Decisions call, and is pinned to `openai/gpt-6-luna`; stale `OPENAI_MODEL` or `IMAGE_DEMO_AGENT_MODEL` values cannot change it. ADK Python uses its documented [LiteLLM connector](https://adk.dev/agents/models/litellm/) for this OpenAI worker. The graph and Test Agent notice use the same pinned model. There is **no silent fallback** between providers, and the browser cannot submit arbitrary provider endpoint URLs.

During live validation Google returned `400 FAILED_PRECONDITION: User location is not supported for the API use`. This blocks this environment's Gemini model access, not the ADK image contract. The OpenAI vision Agent is now pinned to GPT-6 Luna. On 2026-11-05 the OpenAI visual gate and worker completed the readable synthetic invoice, extracting `INV-DEMO-104`, `123.45`, and `SGD`. No location-restriction bypass was attempted.

## Reproducible real API checks

These commands are billable real requests, not offline tests:

```bash
uv run python -m image_decision_demo.evaluate --providers openai gemini
uv run python -m image_decision_demo.evaluate --providers openai --full-chain
```

The evaluator runs the same native-node test path as the drawer, outputs JSON lines with actual answers and elapsed time, and keeps expected answers out of model input. `--full-chain` also calls a real specialist. Provider failures are errors, never passing/guessed results. See [live results and limits](LIVE_RESULTS.md).

Offline regression tests use test-only doubles to verify contracts without billing:

```bash
uv run pytest image_decision_demo classifier_builder -q
npm --prefix custom_web_app/frontend run build
```

There is no mock provider, mock-mode switch, fixture-to-route lookup or local model fallback in the runtime UI.

## Where this fits Atenxion—and what is not integrated yet

The production repo was inspected read-only. `app/workflows/models.py` currently enumerates Agent/router/tool/etc. node types without a classifier type. `app/runtime/agent_chain/agent_service.py` builds its ordinary incoming message as JSON text. `app/runtime/agent_chain/base_agent.py::_event_value` converts Content into text. `app/runtime/agent_node.py` also constructs text-only messages in its standalone path. Adding a classifier card alone would therefore **not** deliver working image inference across those boundaries.

This research scaffold demonstrates the necessary contract: validated upload → actual multimodal Content → native classifier → original Content to selected Agent → typed state/report. A production port needs:

1. A versioned classifier node schema and provider configuration, plus graph compilation and route validation in the Atenxion builder/runtime.
2. A multimodal attachment reference contract carried through ingress and node handoffs; do not JSON-stringify images or strip non-text parts before inference.
3. Authorized artifact storage/loading instead of raw-image session persistence, tenant ownership checks, retention/deletion policy, provider consent and redacted telemetry.
4. Clear handling of unsupported models/media, provider errors, refusals and timeouts; keep Jev images disabled. No inferred success when inference fails.
5. A representative labeled evaluation set and ordinary vision-Agent baseline before choosing a production default.

No production Atenxion files, Mongo/Postgres session stores, banking tools or deployment settings were modified.

## Why a team might want this—and why it might not

The useful separation is **judge readiness → do the work**. A small typed gate can be reused across invoice-processing agents; the extraction Agent focuses on extraction, and a re-upload Agent focuses on helping the user. Routes and full probability distributions are inspectable without parsing free-form prose.

This gate adds a model call on accepted invoices. An ordinary vision Agent can often combine checking and extraction in one call; that may be simpler and cheaper. The demo does not prove net savings. Measure reject frequency, false accepts, extraction accuracy, user recovery, billed image tokens and whole-chain latency against that baseline. Keep exact totals/arithmetic, permissions and side effects in deterministic code. Probabilities are not proof of truth or authorization.

After this example, the same placement can judge whether a screenshot proves a browser action completed, whether extracted fields match the source photo, or whether two visual documents conflict before merging worker results. Those are follow-on scenarios, not implemented claims in this intake template.

## Safety and implementation boundaries

- Up to two PNG/JPEG images, 4 MiB each, at most 4096 pixels per side and 16 megapixels. Actual format/decoding is checked; animation is rejected. EXIF orientation is applied and metadata removed; JPEG is re-encoded, so uploads are not guaranteed byte-identical.
- Each run uses an in-memory ADK session. Raw image bytes are omitted from returned output/state traces (MIME, length and SHA-256 remain) and are not saved to this app's SQLite history. Browser previews live in component memory, not localStorage. Provider retention and external instrumentation are separate concerns; use synthetic data until those are reviewed.
- Typed extraction marks missing required values for review even after an `extract` gate. It does not establish document authenticity, validate financial arithmetic, authorize payments or write customer records.
- Classifier/editor APIs remain loopback-only pending real application authentication. This is a local research tool, not an internet-facing upload service.
- A failed worker preserves any completed gate decision in the returned partial trace, but the overall run remains an error. Safe errors never echo arbitrary upstream request bodies, images or credentials.

OpenAI Docs guidance kept the dedicated Decisions transport distinct from generative worker inference. TypeSafe's dreamer-ready status informed the user's decision to disable Jev images entirely, retaining its single narrow typed judgment for text/JSON and code-owned routing/review policy.
