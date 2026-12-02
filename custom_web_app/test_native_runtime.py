import pytest
from google.adk import Agent, Workflow
from google.adk.apps.app import App

from .native_runtime import require_pinned_adk, runtime_contract, validate_native_root


def test_pinned_runtime_and_native_roots():
    assert require_pinned_adk() == "2.14.0"
    agent = Agent(name="native_root_test")
    assert validate_native_root(agent) is agent
    assert validate_native_root(App(name="test_app", root_agent=agent)) is agent
    assert runtime_contract()["installed_version"] == "2.14.0"
    with pytest.raises(TypeError):
        validate_native_root(object())
