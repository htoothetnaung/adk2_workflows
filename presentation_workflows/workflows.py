"""Select the same independent builder used by direct runs and the canvas.

Each demo owns its questions, evidence, nodes and graph in its own module.
"""

from . import (
    capability_dispatch,
    customer_tone_score,
    efficiency,
    evidence,
    opinionated,
    regression,
    uncertainty,
    verification,
)

WORKFLOW_MODULES = {
    "opinionated": opinionated,
    "efficiency": efficiency,
    "uncertainty": uncertainty,
    "evidence": evidence,
    "verification": verification,
    "regression": regression,
    "customer_tone_score": customer_tone_score,
    "capability_dispatch": capability_dispatch,
}


def build_workflow(config, classifier=None, *, agent_model=None):
    """Delegate graph construction to the selected self-contained demo."""
    try:
        workflow_module = WORKFLOW_MODULES[config.pattern]
    except KeyError as exc:
        raise ValueError(f"Unknown presentation workflow: {config.pattern}") from exc
    return workflow_module.build_workflow(config, classifier, agent_model=agent_model)
