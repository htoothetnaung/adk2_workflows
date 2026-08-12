"""Lower nested agents IR into an ADK 2 Workflow."""

from __future__ import annotations

from typing import Any

from google.adk import Agent, Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, Field, create_model

from translator.ir import AgentNode, Structure
from translator.normalize import normalize_structure, sanitize_id
from translator.patterns import make_classifier_agent, make_delegator_router


def _schema_from_canvas(output_schema: dict[str, Any] | None, model_name: str) -> type[BaseModel] | None:
    if not output_schema:
        return None
    fields: dict[str, Any] = {}
    for key, meta in output_schema.items():
        desc = ""
        typ = str
        if isinstance(meta, dict):
            desc = meta.get("description") or ""
            t = (meta.get("type") or "str").lower()
            typ = {"str": str, "string": str, "int": int, "float": float, "bool": bool}.get(t, str)
        fields[key] = (typ, Field(default="", description=desc))
    return create_model(model_name, **fields)


def _make_llm_agent(spec: AgentNode) -> Agent:
    kwargs: dict[str, Any] = {
        "name": sanitize_id(spec.name),
        "description": spec.description or spec.name,
        "instruction": spec.instruction or f"You are {spec.name}.",
        "mode": "single_turn",
    }
    if spec.model:
        kwargs["model"] = spec.model
    if spec.output_key:
        kwargs["output_key"] = spec.output_key
    schema = _schema_from_canvas(spec.output_schema, f"{sanitize_id(spec.name)}_out")
    if schema is not None:
        kwargs["output_schema"] = schema
    return Agent(**kwargs)


def _store_input(state_key: str = "user_message"):
    def store_input(node_input: str):
        yield Event(state={state_key: node_input})

    store_input.__name__ = "store_input"
    return store_input


def _route_from_state(field_path: str, default_route: str):
    """Route node that reads a dotted path from session state (ifelse lowering)."""

    @node(rerun_on_resume=False)
    def route_from_state(ctx: Context):
        cur: Any = ctx.state
        for part in field_path.split("."):
            if isinstance(cur, BaseModel):
                cur = getattr(cur, part, None)
            elif isinstance(cur, dict):
                cur = cur.get(part)
            else:
                cur = None
                break
        route = str(cur) if cur is not None else default_route
        yield Event(route=route)

    route_from_state.__name__ = f"route_{sanitize_id(field_path)}"
    return route_from_state


def _human_approval_node(spec: AgentNode):
    interrupt_id = sanitize_id(spec.name)
    message = spec.approval_message or "Please approve or reject."

    @node(name=interrupt_id, rerun_on_resume=True)
    def human_approval(ctx: Context, node_input: Any = None):
        resume = ctx.resume_inputs.get(interrupt_id)
        if not resume:
            yield RequestInput(interrupt_id=interrupt_id, message=message)
            return
        text = resume if isinstance(resume, str) else str(resume)
        lowered = text.strip().lower()
        if lowered in {"approve", "approved", "yes", "y"}:
            yield Event(route="approved")
        elif lowered in {"reject", "rejected", "no", "n"}:
            yield Event(route="rejected")
        else:
            yield Event(state={"feedback": text}, route="revise")

    return human_approval


def _infer_ifelse_field(spec: AgentNode) -> str:
    """Best-effort extract state field from first condition like ``route == \"x\"``."""
    if not spec.conditions:
        return "route"
    expr = spec.conditions[0][0]
    # After normalize: ``route == "market_pulse"`` or ``output.route == ...``
    left = expr.split("==")[0].strip().strip("{}").strip()
    return left or "route"


def _build_route_map(
    children: list[AgentNode],
    *,
    key_fn,
) -> dict[str, Any]:
    route_map: dict[str, Any] = {}
    for child in children:
        key = key_fn(child)
        target = _lower_agent_tree(child)
        route_map[key] = target
    return route_map


def _lower_agent_tree(spec: AgentNode) -> Any:
    """Lower a single AgentNode (possibly with sequential_tail) to a Workflow node."""
    head = _make_llm_agent(spec) if spec.model_type == "default" else None
    tail_specs = [
        AgentNode.model_validate(x) for x in (spec.extras.get("sequential_tail") or [])
    ]

    if spec.model_type == "default" and not tail_specs:
        return head

    if spec.model_type == "default" and tail_specs:
        nodes = [head, *[_make_llm_agent(t) for t in tail_specs]]
        edges: list[Any] = [("START", *nodes)]
        return Workflow(name=f"{sanitize_id(spec.name)}_seq", edges=edges)

    if spec.model_type == "delegator":
        return _lower_delegator(spec)

    if spec.model_type == "ifelse":
        # Should be handled at structure level; treat children as a mini workflow.
        return _lower_ifelse_as_workflow(spec)

    if spec.model_type == "humanapproval":
        return _human_approval_node(spec)

    return head or Agent(name=sanitize_id(spec.name), instruction=spec.instruction or "")


def _lower_delegator(spec: AgentNode) -> Workflow:
    route_keys = [sanitize_id(c.name) for c in spec.sub_agents if isinstance(c, AgentNode)]
    # Prefer keys that match condition-style child names
    classifier = make_classifier_agent(
        name=f"{sanitize_id(spec.name)}_classifier",
        instruction=spec.instruction
        or (
            "Choose which specialist should handle the user request. "
            f"Routes: {', '.join(route_keys)}. User message: {{user_message}}"
        ),
        route_keys=route_keys or ["default"],
        description=spec.description,
        model=spec.model,
    )
    router = make_delegator_router(
        name=sanitize_id(spec.name),
        classifier=classifier,
        clarify_interrupt_id=f"{sanitize_id(spec.name)}_clarify",
        clarify_message="Please provide a bit more detail so I can route you correctly.",
    )
    route_map = {}
    for child in spec.sub_agents:
        if not isinstance(child, AgentNode):
            continue
        route_map[sanitize_id(child.name)] = _lower_agent_tree(child)

    return Workflow(
        name=f"{sanitize_id(spec.name)}_workflow",
        edges=[
            ("START", _store_input(), router),
            (router, route_map),
        ],
    )


def _lower_ifelse_as_workflow(spec: AgentNode) -> Workflow:
    field = _infer_ifelse_field(spec)
    default_route = sanitize_id(spec.default_agent or (spec.conditions[0][1] if spec.conditions else "default"))
    # Map condition target names → child nodes by matching sanitized names
    children_by_name = {
        sanitize_id(c.name): c for c in spec.sub_agents if isinstance(c, AgentNode)
    }
    route_map: dict[str, Any] = {}
    for cond, target_name in spec.conditions or []:
        # Extract literal from ``route == "market_pulse"``
        route_key = target_name
        if "==" in cond:
            rhs = cond.split("==", 1)[1].strip().strip('"').strip("'")
            if rhs:
                route_key = rhs
        child = children_by_name.get(sanitize_id(target_name))
        if child is None:
            # try match by route_key
            child = children_by_name.get(sanitize_id(route_key))
        if child is None:
            continue
        route_map[route_key] = _lower_agent_tree(child)

    if default_route not in route_map and route_map:
        # ensure default exists
        first_key = next(iter(route_map))
        route_map.setdefault(default_route, route_map[first_key])

    router = _route_from_state(field, default_route)
    return Workflow(
        name=f"{sanitize_id(spec.name)}_ifelse",
        edges=[
            ("START", router),
            (router, route_map),
        ],
    )


def lower_structure(structure: Structure, *, name: str = "root_agent") -> Workflow:
    """Compile a full nested structure into a root Workflow."""
    structure = normalize_structure(structure)
    chain: list[Any] = []
    pending_route: tuple[Any, dict[str, Any]] | None = None
    edges: list[Any] = []

    # Flatten top-level sequential list; ifelse/delegator become routing stages.
    i = 0
    nodes_seq: list[Any] = []
    while i < len(structure):
        item = structure[i]
        if isinstance(item, list):
            # Parallel group: not fully implemented — lower each branch as nested wf later.
            raise NotImplementedError("Top-level parallel list-of-lists lowering comes next")
        assert isinstance(item, AgentNode)

        if item.model_type == "default":
            agent = _make_llm_agent(item)
            nodes_seq.append(agent)
            # If next is ifelse that reads this agent's output, fuse.
            if i + 1 < len(structure) and isinstance(structure[i + 1], AgentNode):
                nxt = structure[i + 1]
                if nxt.model_type == "ifelse":
                    field = _infer_ifelse_field(nxt)
                    # Prefer output_key.field when present
                    if item.output_key and "." not in field:
                        # conditions often use output.route while output_key is "output"
                        if field == "route":
                            field = f"{item.output_key}.route" if item.output_schema and "route" in (item.output_schema or {}) else field
                    default_route = sanitize_id(
                        nxt.default_agent
                        or (nxt.conditions[0][1] if nxt.conditions else "default")
                    )
                    router = _route_from_state(field, default_route)
                    children_by_name = {
                        sanitize_id(c.name): c
                        for c in nxt.sub_agents
                        if isinstance(c, AgentNode)
                    }
                    route_map: dict[str, Any] = {}
                    for cond, target_name in nxt.conditions or []:
                        route_key = target_name
                        if "==" in cond:
                            rhs = cond.split("==", 1)[1].strip().strip('"').strip("'")
                            if rhs:
                                route_key = rhs
                        child = children_by_name.get(sanitize_id(target_name))
                        if child is None:
                            child = children_by_name.get(sanitize_id(route_key))
                        if child is None:
                            continue
                        route_map[route_key] = _lower_agent_tree(child)
                    edges.append(("START", _store_input(), *nodes_seq, router))
                    edges.append((router, route_map))
                    return Workflow(name=name, edges=edges)
            i += 1
            continue

        if item.model_type == "delegator":
            # Root is the delegator workflow itself (may wrap prior defaults).
            wf = _lower_delegator(item)
            if not nodes_seq:
                wf.name = name
                return wf
            edges.append(("START", _store_input(), *nodes_seq, wf))
            return Workflow(name=name, edges=edges)

        if item.model_type == "ifelse":
            wf = _lower_ifelse_as_workflow(item)
            if nodes_seq:
                edges.append(("START", _store_input(), *nodes_seq))
                # Can't easily splice; return ifelse alone if no prior — else wrap
            wf.name = name
            return wf

        if item.model_type == "humanapproval":
            hitl = _human_approval_node(item)
            route_map = {}
            for child in item.sub_agents:
                if not isinstance(child, AgentNode):
                    continue
                handle = child.extras.get("handle") or sanitize_id(child.name)
                if handle == "approval":
                    route_map["approved"] = _lower_agent_tree(child)
                elif handle == "rejection":
                    route_map["rejected"] = _lower_agent_tree(child)
                else:
                    route_map[sanitize_id(child.name)] = _lower_agent_tree(child)
            edges.append(("START", _store_input(), *nodes_seq, hitl) if nodes_seq else ("START", _store_input(), hitl))
            edges.append((hitl, route_map))
            return Workflow(name=name, edges=edges)

        i += 1

    if not nodes_seq:
        raise ValueError("Empty structure; nothing to lower")
    edges.append(("START", _store_input(), *nodes_seq))
    return Workflow(name=name, edges=edges)
