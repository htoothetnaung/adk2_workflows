# Demo 10: verify extracted fields against the image

A readable invoice can still produce an incorrect extracted reference, total, or
currency. This workflow compares each candidate value with the original image
and shows exactly which fields need review.

## Try it in the existing canvas

From `google-adk-2.0`:

```bash
uv sync --locked --group dev --group browser
npm --prefix custom_web_app/frontend ci
npm --prefix custom_web_app/frontend run build
ADK_PORT=8031 uv run python -m custom_web_app.main
```

Open http://127.0.0.1:8031/explorer/ and select **10 · Verify extracted image
fields**, then **Load graph → Test Agent**. Select **Readable synthetic invoice**
and click the suggested run message. The extraction Agent reads the image; one
real classifier request checks the three resulting fields. Inspect the candidate
values, typed answers, exact questions, and execution trace in the result.

For a clear contrasting example:

1. Close Test Agent. Choose **Verify supplied extraction / OCR result**.
2. Click **Fill values for readable sample**. Change the total from `123.45` to
   `999.99`, then **Apply workflow**.
3. Open **Test Agent**, choose **Readable synthetic invoice**, and run.
4. Inspect whether the classifier flags the total as `mismatch` and ADK follows
   the `review` edge. Repeat with the correct total or the blurred image.

The supplied values are explicit input data, like an existing OCR result; they
are never preselected classifier answers. The verifier always uses the real
selected endpoint. Model judgments on the examples still need human review.

## The two actual ADK graphs

```text
Read image → Extraction Agent → Join saved image + candidate fields
    → FunctionNode: one classify() call, three Choice questions
    → FunctionNode: combine field answers
        supported → Show supported fields
        review    → Show fields needing review
```

In supplied mode, **Read supplied candidate fields** replaces the extraction
Agent in the actual backend graph. It does not run a hidden Agent.

The original image is stored in the ephemeral ADK session. Native
`FunctionNode(parameter_binding="state")` binds `verification_image` and
`invoice_candidate` by parameter name. Its output becomes `node_input` for the
visual verifier. There is no configurable path mapper or custom graph executor.

Three independent field questions use `BaseClassifier.classify()` inside a
FunctionNode because native `ClassifierNode` asks one question per node. Each
field returns `supported`, `mismatch`, `unreadable`, or `missing_value`, plus its
probabilities. A deterministic FunctionNode requires every nonempty candidate
to be supported above the configured probability threshold, then emits the
route followed by native `Workflow` edges. A threshold is an application policy
to evaluate on representative documents, not an accuracy guarantee.

## Where it is useful

- Check OCR or LLM invoice extraction before relying on those values downstream.
- Show a reviewer which field is disputed instead of asking them to recheck
  every field on every invoice.
- Distinguish a readable but mismatching value from a field that cannot be read.
- Place a reusable verification step after an Atenxion document-extraction Agent.

The original invoice-usability demo remains separate. It checks readiness
**before extraction**; this one verifies candidate values **after extraction**.
This demo reports review guidance; it does not create an approval ticket, edit an
invoice, authenticate a document, or authorize a payment.

## Providers and configuration

- Extraction Agent: existing pinned `openai/gpt-6-luna` vision worker; requires
  `OPENAI_API_KEY` in the server `.env` when Agent mode is selected.
- Visual verifier: existing OpenAI Decisions adapter (`POST /v1/decisions`) or
  native Gemini `LlmClassifier`. Gemini uses the configured Google credentials.
- Jev image inputs remain disabled in this demo because the provider marks its
  image support experimental. Jev remains available in the text workflows.
- This workflow owns its upload validator in `media.py`: two images, 4 MiB
  each, PNG/JPEG only, decoded and metadata-stripped before inference.
- Each run uses `InMemorySessionService`; returned traces omit image bytes.
  The browser displays the selected local images; nothing is saved to SQLite.
- Canvas settings/layout can be restored locally, but supplied candidate values
  are cleared on page reload and are not stored in the canvas draft.
- A provider error ends the run with an error; it cannot become a supported
  result. There is no runtime mock option or automatic provider fallback.

Settings are served at `GET /api/image-field-verification/settings`; graph
compilation is `POST /api/image-field-verification/graph`; canvas execution uses
`POST /api/agents/image_field_verification/chat` with `field_verification_config`,
`images`, and `message`.

## Code reading order

1. `config.py`: candidate schema and provider/settings validation.
2. `workflow.py`: questions, provider/model setup, named state binding, nodes,
   and graph edges. It does not import the invoice-intake workflow.
3. `media.py`: this workflow's own upload validation and byte-safe trace format.
4. `service.py`: observed real classifier calls, ADK Runner, ephemeral sessions.
5. `api.py`: settings and the executable graph serialized for the canvas.
6. `../custom_web_app/frontend/src/components/ImageFieldVerificationControls.tsx`:
   provider, candidate source, candidate values, and support threshold.
7. `../custom_web_app/frontend/src/components/AgentChatDrawer.tsx`: uploads and
   field-by-field results, including the input and questions actually sent.

Run the focused native-routing tests:

```bash
uv run pytest -q image_field_verification/test_workflow.py
```

See [the recorded real endpoint smoke results](LIVE_RESULTS.md) for the readable
image, incorrect-total example, and the OpenAI/Gemini responses observed in the UI.

Research is pinned to ADK **2.14.0**. These tests exercise actual ADK graphs with
offline test doubles; they do not establish live-provider visual accuracy.
Production Atenxion compiler/schema integration remains a separate change.

Design references: [TypeSafe OCR field verification cookbook](https://docs.typesafe.ai/cookbooks/ocr_confidence_bounding_boxes)
and [OpenAI Decisions image questions](https://developers.openai.com/api/docs/guides/decisions).
