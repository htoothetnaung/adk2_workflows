import pytest
from google.adk import Workflow
from google.adk.labs.classifiers import BaseClassifier, BinaryAnswer, ClassifierResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import FunctionNode
from google.genai import types

from .agent import Evidence, build_workflow, use_saved_evidence


class RecordingClassifier(BaseClassifier):
    model: str = "test-only"
    probability: float = .95
    seen: dict | None = None

    async def classify(self, *, input, questions):
        self.seen = input
        return ClassifierResponse(answers={"route": BinaryAnswer(probability=self.probability)})


@pytest.mark.parametrize("probability,route", [(.95, True), (.05, False)])
@pytest.mark.asyncio
async def test_native_state_binding_coercion_passthrough_and_routing(probability, route):
    classifier = RecordingClassifier(probability=probability)
    workflow = build_workflow(classifier=classifier)
    sessions = InMemorySessionService()
    runner = Runner(app_name=workflow.name, agent=workflow, session_service=sessions, auto_create_session=True)
    events = []
    try:
        async for event in runner.run_async(user_id="test", session_id="native", new_message=types.Content(role="user", parts=[types.Part(text="How do I dispute a settled duplicate card charge?")])):
            events.append(event)
        session = await sessions.get_session(app_name=workflow.name, user_id="test", session_id="native")
    finally:
        await runner.close()
    assert classifier.seen["request"] == "How do I dispute a settled duplicate card charge?"
    assert classifier.seen["synthetic_fixture"] is True
    native = next(event for event in events if event.node_info and event.node_info.name == "native_evidence_gate")
    assert native.actions.route is route
    assert native.output == classifier.seen
    assert session.state["evidence_decision"]["probability"] == probability
    final = next(event.output for event in reversed(events) if isinstance(event.output, dict) and "received_evidence" in event.output)
    assert final["received_evidence"] == classifier.seen
    assert final["route"] is route


@pytest.mark.asyncio
async def test_missing_native_state_parameter_fails_in_adk():
    binding = FunctionNode(name="read_state", func=use_saved_evidence, parameter_binding="state")
    workflow = Workflow(name="missing_native_state", edges=[("START", binding)])
    runner = Runner(app_name=workflow.name, agent=workflow, session_service=InMemorySessionService(), auto_create_session=True)
    try:
        with pytest.raises(Exception, match="retrieved_evidence"):
            async for _ in runner.run_async(user_id="test", session_id="missing", new_message=types.Content(role="user", parts=[types.Part(text="Not the state value")])):
                pass
    finally:
        await runner.close()
