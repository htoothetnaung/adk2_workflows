# ADK2 + Jev policy workflow

This is a small research fixture showing how Atenxion can add Jev without
changing its existing ADK2 graph model:

```text
request -> tool action -> Jev policy action -> routed policy
                                      | pass/review/block -> finish
                                      ` retry -> bounded_retry -> tool action
```

`jev_policy_action` is an ordinary ADK2 `FunctionNode`. It is the Jev
adapter, not a new graph runtime or a replacement for an Agent node. The
workflow owns side effects and routing. Jev only evaluates the current state
(`user_request`, `tool_name`, `tool_result`, and `attempt`) and returns typed
judgements plus a recommended action.

The retry edge is conditional and the retry counter is explicit. ADK2 permits
routed cycles, but it does not provide a business retry budget for them, so
`JevPolicyAction` turns `retry` into `review` after `MAX_RETRIES`.

## Run in ADK web

From this directory:

```bash
uv sync
set -a; source ../jev_research/.env; set +a
adk web jev_policy_workflow
```

The workflow requires a real TypeSafe call. Set `TYPESAFE_API_KEY` first:

```bash
export TYPESAFE_API_KEY=...
export TYPESAFE_DEFAULT_MODEL=jev-latest
adk web jev_policy_workflow
```

The local fixture deliberately returns an incomplete result on attempt 0 and
a complete result on attempt 1, making the safe retry visible in the ADK2
event trace. Replace `bank_policy_tool` with an Atenxion tool adapter when
connecting this pattern to a real RAG, extraction, or API action.

## Tests

```bash
uv run pytest jev_policy_workflow/test_agent.py -q
```
