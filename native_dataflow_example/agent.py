"""No path parser or mapping DSL: ADK binds state to a named parameter.

The source is a declared synthetic retrieval fixture, not a production search.
The classifier uses the existing real adapter selected on the server.
"""
import os
from typing import Any

from google.adk import Event, Workflow
from google.adk.labs.classifiers import Binary, ClassifierNode
from google.adk.workflow import FunctionNode
from pydantic import BaseModel

from classifier_builder.core import ClassifierConfig, make_classifier


class Evidence(BaseModel):
    request: str
    passages: list[str]
    synthetic_fixture: bool = True


def synthetic_retrieval(node_input: str) -> Event:
    evidence = Evidence(request=node_input, passages=[
        "A settled duplicate card charge requires dispute review; an immediate refund is not guaranteed.",
        "Start a dispute through Support > Card dispute, supplying the transaction reference.",
    ])
    # State and edge output are deliberately DIFFERENT, so the next step
    # demonstrates native state binding rather than accidental pass-through.
    return Event(output="Synthetic retrieval completed.", state={"retrieved_evidence": evidence.model_dump()})


def use_saved_evidence(retrieved_evidence: Evidence) -> Evidence:
    # ADK looks up the parameter name in state and coerces dict -> Evidence.
    # No ctx.state lookup, string path parsing, eval, or custom resolver here.
    return retrieved_evidence


def accept(node_input: Evidence) -> Event:
    return Event(output={"answer": "Evidence judged sufficient. A later Agent could answer from these exact passages; none was called in this plumbing example.",
                         "route": True, "received_evidence": node_input.model_dump()})


def review(node_input: Evidence) -> Event:
    return Event(output={"answer": "Evidence judged insufficient. Request the missing source rather than guessing.",
                         "route": False, "received_evidence": node_input.model_dump()})


def build_workflow(*, classifier: Any = None):
    provider = os.getenv("NATIVE_DATAFLOW_PROVIDER", "jev")
    models = {"jev": "jev-latest", "gemini": "gemini-3.5-flash", "openai": "gpt-6-luna"}
    config = ClassifierConfig(name="native_evidence_gate", provider=provider, model=models.get(provider, "invalid"),
        question=Binary(instructions="Do the supplied passages contain enough information to answer the request? Do not use unstated facts. The fixture flag is not evidence of sufficiency."),
        threshold=.8, answer_key="evidence_decision")
    gate = ClassifierNode(name=config.name, classifier=classifier if classifier is not None else make_classifier(config),
                          question=config.question, threshold=.8, answer_key=config.answer_key)
    source = FunctionNode(name="synthetic_retrieval", func=synthetic_retrieval)
    bound_input = FunctionNode(name="native_state_parameter_binding", func=use_saved_evidence, parameter_binding="state")
    accepted = FunctionNode(name="accept_evidence", func=accept)
    reviewed = FunctionNode(name="request_more_evidence", func=review)
    return Workflow(name="native_dataflow_example", edges=[
        ("START", source, bound_input, gate),
        (gate, {True: accepted, False: reviewed}),
    ])


root_agent = build_workflow()
