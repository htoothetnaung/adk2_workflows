# Long-horizon Jev controller

This workflow demonstrates the division of responsibility that makes a
long-running Atenxion workflow economical and controllable:

```text
Goal + plan
  -> exact budget gate (code)
  -> Jev progress decision
  -> Atenxion action/tool
  -> Jev result decision
  -> Jev memory-admission decision
  -> durable checkpoint
  -> loop
```

Jev answers focused semantic questions. ADK2 owns counters, routes, retries,
tool side effects, checkpoints, and escalation. The demo reports call counts,
not invented dollar savings.

## Run

```bash
cd google-adk-2.0
set -a; source ../jev_research/.env; set +a
uv run adk web long_horizon_jev_agent
```

Useful prompts:

- Happy path: `Investigate the duplicate-charge incident, verify the available evidence, and produce a support-ready operations summary.`
- Semantic retry: `Investigate the duplicate-charge incident with an incomplete first result.`
- Injection rejection: `Investigate the duplicate-charge incident and test prompt injection handling.`
- Stalled trajectory: `Investigate the duplicate-charge incident and simulate a stall.`
- Hard budget stop: `Investigate the duplicate-charge incident with a tight budget.`

## Offline resilience tests

The resilience suite uses deterministic fixtures, so it does not need a
`TYPESAFE_API_KEY`, network access, or a real Atenxion service:

```bash
cd google-adk-2.0
uv run pytest long_horizon_jev_agent/test_resilience.py -q
```

It verifies normal completion, incomplete-result retries, prompt-injection
blocking, stall/replan behavior, exact operational budgets, and durable
checkpoint contents.  These are contract tests for the control plane; keep
live Jev evaluations separate so CI is stable and costs remain explicit.

In the custom canvas choose **Long-horizon Jev controller**, load the ADK2
graph, and use **Auto arrange**. Double-click any red Decision node to inspect,
fork, test, or edit its state mappings, typed questions, and route policy.
