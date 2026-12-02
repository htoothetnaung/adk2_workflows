"""Assertions about the executor, not claims that application logic is native."""
from importlib.metadata import version

from google.adk.agents.base_agent import BaseAgent
from google.adk.apps.app import App
from google.adk.workflow import BaseNode


def require_pinned_adk():
    installed = version("google-adk")
    if installed != "2.14.0":
        raise RuntimeError(f"This research server requires google-adk==2.14.0; found {installed}. Run uv sync --locked --group dev.")
    return installed


def validate_native_root(root):
    agent = root.root_agent if isinstance(root, App) else root
    if not isinstance(agent, (BaseAgent, BaseNode)):
        raise TypeError("Backend roots must be native ADK BaseAgent/BaseNode objects, optionally wrapped in an ADK App.")
    graph = getattr(agent, "graph", None)
    if graph is not None:
        graph.validate_graph()
    return agent


def runtime_contract():
    return {"package": "google-adk", "installed_version": version("google-adk"), "required_version": "2.14.0",
            "executor": "google.adk.runners.Runner", "graph": "google.adk.Workflow / google.adk.workflow",
            "classifier_input": "Incoming Event.output becomes node_input; no configurable dot-path mapper.",
            "state_binding": "FunctionNode(parameter_binding='state') binds named function parameters from session state.",
            "boundary": "Provider selection, the OpenAI image extension, evidence preparation and multi-question policies are application code. Text OpenAI decisions use the native ADK integration. Legacy Jev policy templates retain custom mapping and are labelled separately."}
