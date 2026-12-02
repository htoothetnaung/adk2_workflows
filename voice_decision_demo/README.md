# Voice decision lab — ADK 2.14.0

An isolated demonstration inside the **existing custom_web_app**, not a production voice migration. All semantic inference uses real provider endpoints; there is no mock mode. The read-only policy lookup uses explicitly synthetic data and a controlled delay so the overlap is visible.

## Run

From `google-adk-2.0`:

```bash
uv sync --group dev
uv run python -m custom_web_app.main
```

In another terminal:

```bash
cd custom_web_app/frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173/explorer/ and select **Voice decision lab**. Alternatively build the frontend with `npm run build`, then open http://127.0.0.1:8000/explorer/ on the backend alone.

Set credentials in `google-adk-2.0/.env`, then restart the backend. Never put keys into frontend environment variables.

```dotenv
OPENAI_API_KEY=...
TYPESAFE_API_KEY=...
GOOGLE_API_KEY=...
OPENAI_DECISIONS_MODEL=gpt-6-luna
GEMINI_CLASSIFIER_MODEL=gemini-3.5-flash
TYPESAFE_DEFAULT_MODEL=jev-latest
VOICE_DEMO_MODEL=gpt-live-1
```

Only the selected decision provider needs its key for typed inspection. **Every microphone session requires OpenAI GPT-Live access**, even when Jev or Gemini supplies the decisions. A key being present does not establish entitlement or quota. Gemini can also use the existing ADK Vertex configuration.

## Five-minute walkthrough

1. Select **ClassifierNode**, your available provider, and **Empathy, not generic filler**. Run the lookup with the six-second delay. Expand the input, questions and returned ADK trace. The selected behaviour is a real inference, not a prewritten expected result.
2. Select **classify()** and repeat. The same state answers three independent questions in one call: behaviour, tone, and correction. A FunctionNode combines them. No ClassifierNode secretly contains three questions.
3. Select **ADK Agent baseline** and repeat (Gemini credentials required). It uses an ordinary Agent, the same choices, a structured-output schema, and a function that validates and routes its label. It is a legitimate alternative, not an intentionally weak prompt.
4. Shorten the lookup to 0.3 seconds. No decision is needed before the lookup finishes. Check **caller is speaking** with a long lookup: the graph's code gate uses zero semantic inference calls. Toggle it off while pending to let a semantic decision run.
5. With OpenAI Live access, connect the microphone and ask about a duplicate-charge dispute. Watch the actual caller transcript, client delegation, lookup, decision, guidance submission, assistant transcript and result. Use headphones. Say a correction while the task runs: the old task is invalidated. Ask the revised request again if Live has not created a new delegation. End the session explicitly.
6. Disconnect, select **GPT-Live-only baseline**, reconnect, and repeat the same request/delay. The same Live model and lookup run without ADK semantic decisions. Voice already owns natural conversational timing; decide whether explicit external control adds value.

## The simplest mental model

The **lookup** gets facts. The **classifier** chooses a small behaviour. **Code** enforces timing and freshness. **GPT-Live** turns relevant facts/guidance into natural speech. The decision model does not synthesize audio, execute refunds, or replace the voice model.

`caller transcript → start lookup → capture state → code gate → semantic behaviour → freshness/audio recheck → optional Live guidance`

The lookup runs concurrently. When it finishes, the verified fixture result goes to Live. A late acknowledgement is discarded, not played after the answer.

### Two ADK shapes

`FunctionNode gate → ClassifierNode(Choice, answer_key="voice_behaviour") → typed graph edge → FunctionNode guidance`

`FunctionNode gate → FunctionNode(await classifier.classify(input=state, questions={...})) → combine answers + emit route → FunctionNode guidance`

The first asks one question and automatically routes. The second batches questions and explicitly combines them. Both use the same native `BaseClassifier` interface and real ADK Runner/session state. `answer_key` stores the full answer dictionary, not an array and not the graph's branch definition.

### What questions/state require

`workflow.py` defines reusable criteria once. The UI adapter assembles each `Snapshot` from transcript, tool name/status, elapsed time, audio energy, acknowledgement history and task revision. Builders do not rewrite prompts per caller turn. You still must design input mappings and criteria, just as an Agent needs instructions, tools and context. This work is **not eliminated**, and it may not be worth doing for a small workflow.

Batch dimensions are independent: the tone answer cannot see the behaviour answer. Code decides which answers matter. The correction probability threshold is illustrative, not production-calibrated. Gemini classifier probabilities are model-reported, not a guarantee of correctness.

## Scope and limitations

- GPT-Live uses `POST /v1/live/sessions`, WebRTC media, and client delegation. This is **not** Atenxion's current `agents.realtime.RealtimeRunner` integration. Existing production files are unchanged.
- This demo intentionally uses **app-owned ADK decisions**, not OpenAI's native transcript-trigger Decisions integration. That makes Jev, Gemini and OpenAI interchangeable and makes ADK traces visible. Native triggers are a separate OpenAI-only comparison to add later; they do not invoke ADK ClassifierNode.
- Acknowledgement commands are behavioural instructions, not exact audio clips. `session.instructions.appended` acknowledges injection, not successful playback or verbatim speech. Observe the assistant transcript and audio separately.
- Remote WebRTC audio is measured through a local energy gate; transcripts are not treated as audio completion. Noise, browser suspension and playback policies can affect detection. This is not a production VAD/turn manager.
- Caller speech invalidates pending read-only demo work conservatively. It cannot cancel an already-executed real banking action. Production needs server-owned task revisions, authentication, cancellation and idempotency.
- No fabricated costs, latency wins, confidence guarantees, or naturalness claims. ADK evaluation time is measured per run; provider billing and audio quality require account-backed repeated evaluation.
- All voice-lab routes reject non-loopback clients/foreign origins. Keep the server bound to localhost. Add authentication, authorization, quotas and HTTPS before deployment. Do not expose this research server publicly.
- Classifiers receive only text and JSON here; this demo does not test image support or audio classification. Transcripts can be inaccurate and contain sensitive material; use only non-sensitive demo content.
- A full microphone session cannot be verified without a valid key and GPT-Live access. Initialization is billable; use End voice session for final usage. Unmounting/transport failure may leave final usage unconfirmed.

## Validation

```bash
uv run pytest voice_decision_demo -q
cd custom_web_app/frontend
npm run build
```

Unit tests use isolated test doubles to verify graph contracts, routing and failures; these are not runtime modes or provider options.

## Sources checked during implementation

- [ADK ClassifierNode](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/classifier_node/index.md)
- [OpenAI voice + Decisions](https://developers.openai.com/api/docs/guides/decisions-voice)
- [GPT-Live WebRTC](https://developers.openai.com/api/docs/guides/voice-webrtc)
- [Client delegation and transcript state](https://developers.openai.com/api/docs/guides/live-delegation)
- [TypeSafe state](https://docs.typesafe.ai/concepts/state) and [Choice](https://docs.typesafe.ai/primitives/choice)

The installed ADK 2.14.0 implementation, not an older illustrative API snippet, was used to validate constructor and runtime behaviour.
