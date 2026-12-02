# Browser research · Verify completion

One real-browser workflow, five backend variants, native ADK **2.14.0** routing.
There is no mock runtime or fallback model.

## Start

From the research repository root:

```bash
cd /home/kevin/Documents/Brillar_job/main_codebase/google-adk-2.0
uv sync --group dev --group browser
uv run playwright install chromium
cd custom_web_app/frontend
npm ci
npm run build
cd ../..
ADK_PORT=8013 uv run --group browser python -m custom_web_app.main
```

Open `http://127.0.0.1:8013/explorer/`. If that port is already serving the old
backend, stop/restart that process yourself, or use another port. The implementation
preview uses **8025** and does not replace the existing backend process.

In the selector, choose **Browser research · Verify completion**, **Load graph**,
then **Test Agent**. The runner chooses scenarios, evidence track and verifier;
changing verifier loads its actual backend graph. Arbitrary canvas edits and
classifier-drawer edits do not compile into this fixed benchmark contract.

Server-owned root `.env` credentials:

```dotenv
OPENAI_API_KEY=your-valid-key
GOOGLE_API_KEY=your-google-key
TYPESAFE_API_KEY=your-typesafe-key
```

`GEMINI_API_KEY` or configured Vertex AI credentials can replace `GOOGLE_API_KEY`.
Every full browser variant needs OpenAI access for the common actor. Key presence
does not prove endpoint/model access. Reload the backend after changing `.env`.
Do not paste keys into the UI, reports or chat.

**Validation on November 4, 2026:** the configured OpenAI key returned HTTP 401
(invalidated). Gemini and Jev text verification and Gemini image verification
succeeded on actual captured evidence. Full task comparisons and the repeated
benchmark still require a valid OpenAI key; no winner is established.

## What executes

```text
START → open_public_browser → browser_action_budget → browser_step_agent
                                    ↑                       ↓
                                    └ execute_and_observe ← dispatch_browser_proposal
                                    ↑                       ↓ completion claim
                         repair_rejected_answer ← selected verifier
                                                         ├ complete → browser_result
                                                         └ blocked → browser_stopped
```

The Agent emits one `BrowserAction` through a Pydantic `output_schema`. It has no
direct Playwright access. A FunctionNode resolves observed control IDs, executes
one action, and emits new URL/text/control/screenshot evidence. ADK passes that
`Event.output` through graph edges; no custom input-source mapper or scheduler is
used. A guard FunctionNode enforces 12 actions (including initial open), two
rejected completion claims and a whole-task 180-second timeout.

The default actor and ordinary verifier are `LiteLlm("openai/gpt-6-luna")`, standard
processing, `reasoning_effort="none"`. Gemini uses native `LlmClassifier` with
`Gemini(model="gemini-3.5-flash-lite")`: **an LLM generating structured output**,
not a separate specialized decision model. The benchmark's Gemini default can be
set using `BROWSER_GEMINI_MODEL`; paid scheduling refuses unknown price entries
until an explicit verified rate is added to `metrics.py`. Jev is pinned to
`jev-1.14.0`; images are disabled.

The five variants differ only at claimed completion:

- `agent_only`: finish directly on the browser Agent's judgment. No verifier.
- `llm_verifier`: ordinary GPT-6 Luna verifier Agent, constrained three-route JSON.
- `openai`: native ClassifierNode + dedicated `/v1/decisions` adapter.
- `gemini`: native ClassifierNode + native `LlmClassifier`.
- `jev`: native ClassifierNode + native `TypesafeClassifier`.

The latter four share one question and the meanings of `complete`, `incomplete`,
`blocked`. The classifier's `answer_key="browser_completion"` stores its typed
judgment separately; the node's selected route controls a native Workflow edge.
The original evidence—not the judgment—is passed downstream.

## Code responsibilities

Read in this order:

1. `config.py`: typed actions, provider variants, run/budget/track validation.
2. `workflow.py`: actual Agent, FunctionNode and ClassifierNode construction and
   graph loops. `Runtime.content()` emits text/JSON or the same text plus a PNG.
3. `browser.py`: isolated real Chromium contexts, public-domain/read-only policy,
   observation-bound handles, changed/stale-control rejection and cleanup.
4. `scenarios.py`: nine public goals and private source checks/deterministic grades.
   Expected answers are never inserted into `Runtime.evidence()`.
5. `providers.py` / `metrics.py`: real provider adapters and usage observation,
   conservative scheduling reservations, cached-token handling and cost estimates.
6. `service.py`: runner lifecycle, seeded sequential schedule, independent grading,
   common-evidence replay and cancellation. Loops are in ADK, not this service.
7. `store.py` / `api.py`: SQLite events/trials, SSE, JSON/CSV and screenshots.
8. `custom_web_app/frontend/src/components/BrowserBenchmarkPanel.tsx`: runner and
   replay alongside the existing BuilderCanvas; no second frontend.

Core setup (see `workflow.py` for the runnable graph):

```python
from google.adk import Agent, Workflow
from google.adk.workflow import FunctionNode
from google.adk.labs.classifiers import ClassifierNode
from browser_decision_benchmark.config import BrowserAction
from browser_decision_benchmark.providers import actor_model, classifier
from browser_decision_benchmark.workflow import COMPLETION_QUESTION

# Generative planning: an Agent proposes an action, not a classification.
actor = Agent(name="browser_step_agent", model=actor_model(ledger=None),
              mode="single_turn", include_contents="none",
              output_schema=BrowserAction)

# In the actual graph this async function executes/observes Playwright.
executor = FunctionNode(name="execute_and_observe", func=execute_one_action)

# Typed verification: one question, one native outgoing route.
verifier = ClassifierNode(name="browser_completion_check",
    classifier=classifier(config), question=COMPLETION_QUESTION,
    answer_key="browser_completion")

# No string-parsing router is needed around ClassifierNode.
workflow = Workflow(name="chain", edges=[
    ("START", verifier),
    (verifier, {"complete": done, "incomplete": repair, "blocked": stop}),
])
```

`execute_one_action`, `config`, `done`, `repair`, and `stop` above are explanatory
placeholders, not another implementation. The complete implementations and all
cycle edges are in `build_workflow()`; run through the benchmark API/CLI so an
isolated browser lifecycle is allocated. Loading `agent.py` alone displays the
graph but intentionally cannot open an unmanaged browser through generic chat.

## Evaluate fairly

Live showcase: one task/repetition. Repeated benchmark: choose **All nine tasks**,
**Compare all eligible variants**, three repetitions, seed 17, US$5 budget. Text
defaults to 135 sequential trials; image track excludes Jev (108 trials). Do not
combine the two tracks when claiming gains.

Each task is independently checked against freshly fetched public source pages.
Unavailable/drifted sources are environment failures, not model errors. The nine
tasks cover full catalog product details and bounded category comparisons,
Python 3.13 deque/JSON/pathlib references, and Wikipedia biography/language facts.
Books to Scrape is explicitly a public sandbox.

Same captured evidence replay uses actual saved completion claims plus real
initial-page/no-answer negative checkpoints. The latter are easy negatives; they
are labelled, not synthetic provider responses. Every selected verifier receives
the identical evidence object/hash (and identical image in the image track).
The model call is new and real. Inspect sample class balance and provenance;
an initial-page-only corpus cannot establish completion-verification quality.
Replay loads its own actual verifier-only graph in the canvas: captured evidence
feeds the selected verifier, not the browser actor. Gemini/Jev-only replay does
not require an OpenAI credential once a captured source run exists.

Reports include attempts, valid graded samples, environment/provider failures,
field accuracy, false completions/rate, actions, retries, median/p95 latency,
Wilson 95% success intervals, browser time and actor/verifier usage/cost.
Replay's success rate means **agreement with the independent checkpoint label**,
not completion of a browser task. Error latency remains in trial records; the
aggregate accuracy/latency comparison excludes failed provider-access attempts.

Token counts come from responses. USD is a standard public list-price estimate,
not an invoice. Missing usage/pricing is `null` / unavailable, never zero.
Budget accounting separately retains a conservative allowance for unknown usage;
it is not a claim that this amount was charged. Reservations happen before every
call. Automatic retries are disabled; recovery is an explicit graph transition.
An actor authentication failure stops scheduling remaining tasks.

Run this locally in one backend worker. Browser contexts are per-trial and close
on success, failure, cancellation and timeout. Runs do not resume an in-memory
browser after restart; interrupted runs remain inspectable. The API is localhost
only and not a production authenticated multi-tenant service.

## CLI / exports

```bash
# No model calls: check all sources and navigate each site.
uv run --group browser python -m browser_decision_benchmark.run --preflight

# Real endpoints, one case / all five variants.
uv run --group browser python -m browser_decision_benchmark.run \
  --scenario books_details --budget 1 --output /tmp/browser-showcase.json

# 135 planned trials, stop scheduling when budget cannot cover the next call.
uv run --group browser python -m browser_decision_benchmark.run \
  --mode benchmark --scenario all --repetitions 3 --budget 5 \
  --output /tmp/browser-benchmark.json

# Four verifier endpoints on the same captured observations.
uv run --group browser python -m browser_decision_benchmark.run \
  --mode replay --source SOURCE_RUN_UUID --scenario all \
  --variants llm_verifier,openai,gemini,jev --repetitions 3 --budget 5 \
  --output /tmp/browser-replay.json

uv run --group browser pytest -q browser_decision_benchmark
```

Use the runner's saved-run selector and JSON/CSV links to export results.
JSON includes actual observations/events, judgments, usage and source provenance.
Screenshots live under `.browser_benchmark/artifacts`; SQLite is
`.browser_benchmark/runs.sqlite3`. `BROWSER_BENCHMARK_DATA_DIR` relocates both.
Keep this folder when handing over a run. Do not run CLI jobs concurrently with
the single-worker UI server; startup recovery assumes it owns active runs.

Local API operations under `/api/browser-benchmark`: GET `catalog`, POST `graph`,
GET/POST `runs`, GET `runs/{id}`, POST `runs/{id}/cancel`, GET `runs/{id}/events`,
GET `runs/{id}/report.json`, GET `runs/{id}/report.csv`, and GET
`artifacts/{run}/{trial}/{image}.png`. SSE reconnect uses Last-Event-ID.

## Authenticated Atenxion standup draft

The canvas also has a separate **Atenxion standup · review before save** workflow
for the real Brillar board. It is intentionally not a public-benchmark scenario:
it uses a fresh isolated Playwright context, the GPT-6 Luna browser Agent, and a
selected native ADK `ClassifierNode` (OpenAI Decisions, Gemini `LlmClassifier`,
or Jev `TypesafeClassifier`). Login is performed by backend code; credentials
are never added to the Agent input or browser trace.

Configure these only in the backend `.env` (never in the browser UI or reports),
then restart the server:

```dotenv
BRILLAR_BOARD_EMAIL=your-board-email
BRILLAR_BOARD_PASSWORD=your-board-password
```

The login step waits for the email/password form and the authenticated redirect
before reopening the project standup. A slow client-side login is not treated as
a failed login after a fixed delay. Expected startup failures are shown in the
UI with a `Board sign-in` or `Project navigation` message. The credentials badge
only reports that environment variables are present; it does not verify login.

Test Agent requires today's task names. Notes/progress, blockers, and a linked
item are optional; blank optional inputs leave their existing board values
unchanged. Enter `None` explicitly if you want that text staged as the blocker
value. It includes the supplied tasks without removing existing ones, using
`+ Add task` to create unsaved draft rows when needed. It stages the matching
form fields and leaves existing issue/research links unchanged unless a new link was requested.
The agent may not mark tasks complete, alter dates, navigate outside the
configured standup, or save. The selected classifier checks the supplied values
and tasks before review; omitted optional values do not block review. On a
passing result, inspect the temporary screenshot and fields; the
separate **Save standup…** button asks for confirmation before allowing one
same-origin standup write. Discard closes the isolated context without saving.

Browser actions use the shared typed `ResultField` schema, compatible with
OpenAI strict structured output. The executor receives a typed `node_input`
through ADK's native FunctionNode binding. After `needs_changes`, a FunctionNode
reads the saved `standup_review` answer from `Context.state` and includes it in
the next Agent input. Rejected browser actions also include feedback. Native
Workflow edges retry within ten action attempts and at most two rejected
completion claims; a failed claim cannot create an unbounded review loop.

The standup page and the supplied draft are sent to the selected model provider
for this run, so the UI requires explicit provider-processing consent. Do not
run it with information that is not authorized for that provider. In contrast
to the public benchmark, the standup workflow stores no events, draft text,
browser state, or screenshots in SQLite or on disk. It keeps a pending draft in
backend memory for at most ten minutes; server restart discards it. Only
`board.brillar.ai` is permitted, and network writes are blocked except for the
login request and the one user-confirmed save. External SSO, MFA, CAPTCHA, or an
unrecognized login form fails closed and requires manual resolution; credentials
are not sent to an external identity-provider site.

This is a research prototype, not a production secure browser service. Run the
backend bound to localhost as documented above. The standup path is not included
in repeated accuracy/cost benchmarks, and its drafts are not shared with the
public-site replay store.

## Atenxion boundary

The adjacent `atenxion-agentic-gemini-2.0/pyproject.toml` pins ADK **2.8.0**.
Its installed `atenxion_tools/tools/browser_use_tool.py` exposes
`BrowserUseTool.run_browser_automation(task)` and internally calls a Browser-Use
Agent's `run(max_steps=...)`: one outer tool call, not this checkpoint graph.
This research follows its Agent/tool/Workflow separation, but makes intermediate
browser evidence explicit so a verifier can influence retries. No production
schema, compiler, secrets or dependencies were changed. Production adoption
requires a separately tested ADK upgrade, typed node schema, authenticated run
lifecycle, browser isolation and trace/usage integration.

## Official references / pricing provenance

- [ADK ClassifierNode](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/classifier_node/index.md)
- [ADK LlmClassifier](https://github.com/google/adk-python/blob/main/docs/guides/labs/classifiers/llm_classifier/index.md)
- [OpenAI Decisions](https://developers.openai.com/api/docs/guides/decisions)
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing)
- [Gemini pricing](https://aistudio.google.com/docs/pricing)
- [TypeSafe models](https://docs.typesafe.ai/models)
- [Playwright browser installation](https://playwright.dev/python/docs/browsers)

Rates are dated November 4, 2026 in `metrics.py`; recheck them before interpreting
a later run. A successful local smoke does not establish regional/account access
for another environment.
