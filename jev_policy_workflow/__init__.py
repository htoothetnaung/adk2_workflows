"""A small ADK2 + Jev policy-gate experiment.

The package deliberately uses ADK2's existing ``FunctionNode`` and routed
``Edge`` primitives.  Jev is an action adapter, not a second graph runtime.
"""

from .agent import root_agent

__all__ = ["root_agent"]
