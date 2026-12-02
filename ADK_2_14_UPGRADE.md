# Research upgrade to Google ADK 2.14.0

Verified November 10, 2026. Scope: this research repository, including its two
self-contained Python subprojects. The adjacent production Atenxion backend
was not upgraded.

## What Google changed

The [official 2.14.0 release](https://github.com/google/adk-python/releases/tag/v2.14.0)
adds `OpenAIDecisionsClassifier`, typed classifier refusals, classifier request
labels, and multi-run/parallel evaluation. It also includes broader runtime,
environment, tool and session changes; it is not solely a classifier release.

The [official OpenAI classifier guide](https://github.com/google/adk-python/blob/main/docs/guides/integrations/openai/openai_decisions_classifier/index.md)
documents the public import:

```python
from google.adk.integrations.openai import OpenAIDecisionsClassifier
from google.adk.labs.classifiers import Choice, ClassifierNode

classifier = OpenAIDecisionsClassifier()  # OPENAI_API_KEY
router = ClassifierNode(
    name="intent_classifier",
    classifier=classifier,
    question=Choice(
        instructions="Which team should handle this request?",
        criteria={"billing": "Charges and refunds", "technical": "Bugs and outages"},
    ),
    answer_key="department_decision",
)
```

The native adapter uses `AsyncOpenAI.post("/decisions", ...)`, which reaches
`POST /v1/decisions` on the standard OpenAI base URL. It does not use Chat
Completions. `client=` is the public configuration point for timeouts/retries.

The core graph contract is retained:

- `ClassifierNode`: one Choice or Binary question, one route, unchanged input
  forwarded downstream, full answer optionally stored under `answer_key`.
- `threshold`: Binary only. Choice follows the chosen label.
- `classify()`: named Choice/Binary/Score questions can share one input. A
  FunctionNode implements any combination or score-to-route application policy.
- Jev continues through `TypesafeClassifier`; Gemini through `LlmClassifier`.
- Classifier APIs remain experimental.

## Important image distinction

The [OpenAI endpoint](https://developers.openai.com/api/docs/guides/decisions)
supports images, but **ADK 2.14.0's native OpenAI adapter accepts text/JSON only**.
This was checked against the installed wheel, including its `_input_to_text`
implementation, and verified with a test that rejects images before transport.

Text workflows now instantiate the exact public native class. Image workflows
explicitly select `OpenAIImageDecisionsClassifier` in
[`openai_images.py`](decision_provider_chain/decision_provider_chain/openai_images.py).
It subclasses the native class and only adds image content encoding. It reuses
the pinned ADK question conversion and typed answer/refusal validation helpers.
Those helpers are private and are a version-sensitive dependency confined to
that file; future upgrades must retest or replace this extension. No image is
silently converted to OCR, and no other provider is substituted.

Jev images remain disabled. Gemini images continue through native LlmClassifier
with a vision-capable model. The provider catalog and classifier drawer explain
the OpenAI native-versus-image distinction.

## Code changes and reading order

1. [`pyproject.toml`](pyproject.toml),
   [`decision_provider_chain/pyproject.toml`](decision_provider_chain/pyproject.toml),
   [`atenxion_bank_agent_offical/pyproject.toml`](atenxion_bank_agent_offical/pyproject.toml):
   exact 2.14.0 pins with the OpenAI extra; all three lockfiles and environments
   were updated.
2. [`providers.py`](decision_provider_chain/decision_provider_chain/providers.py):
   the old custom OpenAI BaseClassifier implementation was deleted.
   `OpenAIDecisionsClassifier` is now a native import/re-export.
   `create_openai_classifier()` supplies an AsyncOpenAI client, defers missing-key
   errors until inference, and optionally selects the separate image extension.
3. [`classifier_builder/core.py`](classifier_builder/core.py),
   [`simple_decision_demo/core.py`](simple_decision_demo/core.py), and
   [`recipe_decision_showcase/providers.py`](recipe_decision_showcase/providers.py):
   shared text-provider construction now returns the native class. Image intake,
   field verification and optional screenshot workflows request the extension.
4. [`browser_decision_benchmark/providers.py`](browser_decision_benchmark/providers.py):
   response hooks still capture actual usage, model version and HTTP status.
   Benchmark SDK retries stay disabled so the ledger cannot miss hidden attempts.
5. [`custom_web_app/native_runtime.py`](custom_web_app/native_runtime.py):
   startup enforces 2.14.0. Runtime metadata and active UI/docs were updated.

Observation wrappers and application policies still exist. They are not new
provider implementations or alternative graph schedulers.

## Refusal policy

The native adapter can return `RefusalAnswer` for one question while answering
others. Native ClassifierNode raises WorkflowDataError when its routing question
is refused. Required multi-question policies now call
`require_decision_answers()` before combining results. A refused safety check
cannot become a default probability or a passing result. The larger trajectory
audit records that provider as unavailable and uses its existing control policy.

## Validation performed

- Main research suite: **351 passed**, executed against ADK 2.14.0.
- Standalone decision-provider environment: **10 passed**, using its own Python
  3.13 environment and updated lockfile.
- Standalone bank environment: **6 passed**, using its own Python 3.12 environment.
  These standalone checks overlap the main suite; they are not extra unique cases.
- Frontend: TypeScript and production Vite build passed.
- Full web application: `/api/runtime/native` reports 2.14.0; frontend and provider
  catalog return HTTP 200. Twelve existing workflow graph endpoints compile,
  including all six problem workflows, both image workflows, browser research,
  standup draft, the unified classifier and native state-binding example.
- Native endpoint transport tests cover batched JSON, named answers, typed
  refusals, score/binary answers, model version, image encoding, actual usage
  hooks, and a rate-limit response with exactly one benchmark HTTP attempt.
- One real native OpenAI request with a synthetic duplicate-charge ticket
  returned `billing`, probabilities `{billing: 1.0, technical: 0.0}`, and model
  version `gpt-6-luna`.
- One real image-extension request with the repository's synthetic invoice
  returned `extract`, probabilities `{extract: 0.97, request_reupload: 0.02,
  manual_review: 0.01}`, confidence 0.96, and model version `gpt-6-luna`.

The two live calls are integration smoke checks, not an accuracy or cost
benchmark. They did not run the authenticated board workflow. Historical live
reports, benchmark JSON/CSV, screenshots and generated slide artifacts retain
their original results and original ADK 2.13 provenance. The upgrade does not
resolve a board login/route failure by itself.

The offline OpenAI SDK transport tests needed execution outside this session's
restricted sandbox because its async worker stalled inside the sandbox. They
passed there without changing application behavior. Upstream experimental and
Pydantic graph-serialization deprecation warnings remain.

## Run after the upgrade

Stop the previous backend with Ctrl+C so it releases port 8044 and unloads its
old imported ADK modules. Then:

```bash
cd /home/kevin/Documents/Brillar_job/main_codebase/google-adk-2.0
uv sync --locked --group dev --group browser
npm --prefix custom_web_app/frontend run build
ADK_PORT=8044 uv run --locked python -m custom_web_app.main
```

Open <http://127.0.0.1:8044/explorer/> and refresh the page. This backend serves
the built frontend; a separate frontend process is unnecessary for the showcase.

Verify the version independently with:

```bash
uv run --locked python -c 'from importlib.metadata import version; print(version("google-adk"))'
```
