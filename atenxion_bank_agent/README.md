# Atenxion Bank Agent Chain

This is the canonical research graph for the Atenxion Bank customer-support
scenario. It preserves the production-shaped specialist routes while making
Jev policy gates visible as first-class `Decision` nodes in the canvas:

`input guardrails → intent routing → specialist → tool response validation → answer validation`

The specialists remain ordinary ADK2 `Agent` nodes. The smaller graph uses one
`general_support_service` agent for account, competitor, safety, fraud, and
general-support requests. Highly angry requests are routed to a
`human_review` RequestInput node before that agent. Jev only supplies typed
semantic judgments; ADK2 owns routing, retries, tool calls, side effects, and
human-review branches. Run it with a live `TYPESAFE_API_KEY` when executing the
workflow, or load it in the canvas to inspect the graph without invoking Jev.

The `decision_intent_router` template now includes an ordered `anger_level`
Score question with five levels. Scores 3 and 4 route to `human_review` before
the normal intent route is considered. This is a policy threshold, not a claim
that sentiment alone proves a customer is unsafe; tune the threshold in the
Decision node if your escalation policy changes.

## Production-shaped tool simulation

The Action nodes use a real OpenAI model to simulate the response contracts of
the Atenxion tools without touching production services or databases:

- `validated_search_bank_policy` returns ranked passages with `source`,
  `relevance_score`, and `content`, matching the current RAG tool's useful
  payload.
- `validated_extract_document_fields` returns source evidence, task IDs,
  invoice fields, and `parse_errors`, matching the document-extraction
  workflow's verification seam.
- Account, transaction, refund, and support actions return structured sandbox
  data and never claim that a real side effect occurred.

Each result is marked `simulated: true`, published under the Action's name as
its `output_key`, and copied to `state.tool_result` for the generic Jev tool
gate. Specialist agents likewise publish typed output under their Agent name.

Set `OPENAI_API_KEY`. The research tool helpers and specialist Agents are pinned
to `gpt-6-luna` (the specialist adapter adds the provider prefix required by LiteLLM).

In the canvas, select a Decision node and use **Input data** to map:

- Current user request
- Workflow state
- Previous Agent output, for example `products_info.answer`
- Previous Action/tool output, for example
  `validated_search_bank_policy.documents`

The UI stores a safe `state.*` path; it never executes arbitrary Python or
JavaScript expressions.

## Inspect the test evidence

The corpus merges two local, inspectable sources:

- [`knowledge_base.txt`](knowledge_base.txt): controlled policy fixtures, the
  default invoice source, and explicit sandbox facts.
- [`combined_atenxionbank.md`](combined_atenxionbank.md): the supplied snapshot
  of Atenxion demo-bank product and card pages.

The RAG simulator parses the combined Markdown into source-labelled chunks and
uses a generic local lexical prefilter before an LLM ranks a small candidate
set. This keeps real-scenario tests practical without sending the whole source
snapshot on every request. Compare the source text with the tool result and
the final answer when assessing grounding or hallucination.

For the RAG path, the simulator lets the LLM choose and score known candidate
passages, but it restores the exact canonical passage text and discards an
unknown source. The resulting `retrieval_warnings` make any mismatch visible;
Jev then judges relevance, answer evidence, and prompt-injection risk over the
canonical result.

The Test Agent drawer also shows a timing summary. It separates measured Jev
decision time and measured simulated-tool model time from the remaining
specialist-model and ADK2 orchestration time. This makes it possible to see
whether a slow turn is caused by a Jev gate, an LLM-backed tool, or the rest of
the chain.
# Atenxion Bank Agent · Jev recovery demo

The chain uses one shared Jev tool-result gate and one shared Jev answer gate.
When a tool gate returns `retry`, ADK2 does not rewind the graph. The explicit
`retry_tool_action` FunctionNode invokes only the selected upstream action again
with a unique attempt id, then returns to the same Jev gate. Answer validation
is handled by the single `decision_answer_validation` node.
The retry budget is bounded by `ATENXION_JEV_MAX_NODE_RETRIES` (default `2`);
exhaustion routes to `review`.

Retries are only for recoverable tool failures. If document extraction has no
source document, the action returns `required_document_missing`, the shared
Jev gate routes to `review`, and the extraction action is not called again.
When a document is present but its fields are incomplete or temporarily
malformed, the normal Jev tool policy may still choose the bounded retry path.

Try these chat messages in the Test Agent drawer:

- `simulate tool retry: what is the status of transfer TX-104?` — the first
  API-shaped Action result is intentionally incomplete, Jev requests a local
  retry, and the second attempt is checked again.
- `My account is locked and I cannot log in.` — normal account-support flow,
  without a fixture-induced retry.

The `Jev node recovery` line in the chat shows the target node and attempt
number. This is a research fixture only; real Atenxion actions must also be
idempotent before enabling retries for side effects such as payments or refunds.
