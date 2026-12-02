import pytest

from . import agent


class FakeState:
    def __init__(self, values):
        self.values = dict(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def __setitem__(self, key, value):
        self.values[key] = value

    def to_dict(self):
        return dict(self.values)


class FakeContext:
    def __init__(self, values):
        self.state = FakeState(values)
        self.runs = []

    async def run_node(self, node, **kwargs):
        self.runs.append((node, kwargs))


@pytest.mark.asyncio
async def test_action_retry_reinvokes_only_selected_action(monkeypatch):
    target = object()
    monkeypatch.setitem(agent.action_nodes, "demo_action", target)
    ctx = FakeContext({"last_action_node": "demo_action", "retry_attempts": {}})

    event = await agent.retry_action_node(ctx)

    assert event.actions.route == "recheck"
    assert ctx.runs == [(target, {"run_id": "jev_action_retry_demo_action_1"})]
    assert ctx.state.get("retry_attempts")["retry:demo_action"] == 1


@pytest.mark.asyncio
async def test_action_retry_is_bounded_and_routes_review(monkeypatch):
    target = object()
    monkeypatch.setitem(agent.action_nodes, "demo_action", target)
    ctx = FakeContext({
        "last_action_node": "demo_action",
        "retry_attempts": {"retry:demo_action": agent.MAX_SEMANTIC_RETRIES},
    })

    event = await agent.retry_action_node(ctx)

    assert event.actions.route == "review"
    assert event.output["retry"]["exhausted"] is True
    assert ctx.runs == []


@pytest.mark.asyncio
async def test_agent_retry_reinvokes_only_selected_specialist(monkeypatch):
    target = object()
    monkeypatch.setitem(agent.agent_nodes, "products_info", target)
    ctx = FakeContext({"last_agent_node": "products_info", "retry_attempts": {}})

    event = await agent.retry_specialist_agent(ctx)

    assert event.actions.route == "recheck"
    assert ctx.runs == [(target, {"run_id": "specialist_retry_products_info_1"})]


def test_inline_document_detection_does_not_treat_an_invoice_reference_as_source() -> None:
    assert agent._inline_document_source(
        "Extract the total payable amount from invoice INV-104."
    ) == ""
    inline = (
        "invoice ID INV-104; supplier Brillar Supplies; subtotal SGD 90.00; "
        "tax SGD 9.00; total payable SGD 99.00"
    )
    assert agent._inline_document_source(inline) == inline


@pytest.mark.asyncio
async def test_missing_document_is_not_sent_to_extraction_or_retry(monkeypatch):
    async def fail_if_called(*_args, **_kwargs):
        raise AssertionError("the extraction model must not run without a document")

    monkeypatch.setattr(agent, "simulate_extraction_tool", fail_if_called)
    ctx = FakeContext({
        "request": "Extract the total payable amount from invoice INV-104.",
        "document_text": None,
        "document": None,
        "extracted": None,
        "retry_attempts": {},
    })

    event = await agent.document_extraction_tool(ctx)

    assert event.output["error_code"] == "required_document_missing"
    assert event.output["retryable"] is False
    assert ctx.state.get("document") is None
