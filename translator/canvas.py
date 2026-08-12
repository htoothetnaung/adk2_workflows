"""Extract nested agents[] IR from Atenxion freeflow canvas JSON."""

from __future__ import annotations

from typing import Any

from translator.ir import AgentNode, Structure


def _fields(node: dict[str, Any]) -> dict[str, Any]:
    data = node.get("data") or {}
    return data.get("fields") or {}


def _node_to_agent(node: dict[str, Any]) -> AgentNode:
    fields = _fields(node)
    name = fields.get("name") or (node.get("data") or {}).get("label") or node["id"]
    model_type = fields.get("model_type") or "default"
    if node.get("type") == "ifelse":
        model_type = "ifelse"
    elif node.get("type") == "humanapproval":
        model_type = "humanapproval"

    conditions = fields.get("conditions")
    if not conditions and fields.get("conditionsArray"):
        conditions = [
            [c["conditionString"], c["agentName"]]
            for c in fields["conditionsArray"]
        ]

    return AgentNode(
        name=name,
        model_type=model_type,
        description=fields.get("description") or "",
        instruction=fields.get("instruction") or "",
        model=fields.get("model"),
        output_key=fields.get("output_key") or None,
        output_schema=fields.get("outputSchema") or None,
        temperature=fields.get("temperature"),
        conditions=conditions,
        default_agent=fields.get("default_agent") or None,
        approval_message=fields.get("approval_message"),
        approval_agent=fields.get("approval_agent"),
        rejection_agent=fields.get("rejection_agent"),
        extras={
            "original_name": name,
            "canvas_id": node["id"],
            "tools": fields.get("tools") or [],
        },
    )


def _out_edges(
    edges: list[dict[str, Any]], source_id: str
) -> list[dict[str, Any]]:
    return [e for e in edges if e.get("source") == source_id]


def _find_start(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    for node in nodes:
        if node.get("type") == "startNode" or node.get("id") == "start":
            return node
    raise ValueError("Canvas has no startNode")


def canvas_to_structure(canvas: dict[str, Any]) -> Structure:
    """Walk canvas nodes/edges into nested agents[] IR.

    Supports the common freeflow shapes used by the three example agents:
    linear chains, ifelse fan-out, delegator fan-out, humanapproval branches.
    Does not reimplement the full atenxion-backend merger; join/parallel
    detection beyond simple fan-out is best-effort.
    """
    nodes = {n["id"]: n for n in canvas.get("nodes") or []}
    edges = canvas.get("edges") or []
    start = _find_start(list(nodes.values()))
    first_edges = _out_edges(edges, start["id"])
    if not first_edges:
        return []

    visited: set[str] = set()

    def walk_from(node_id: str) -> Structure:
        if node_id in visited:
            return []
        node = nodes.get(node_id)
        if not node or node.get("type") in {"startNode", "endNode"}:
            return []
        visited.add(node_id)

        agent = _node_to_agent(node)
        outs = _out_edges(edges, node_id)

        if agent.model_type == "ifelse":
            # Attach each condition branch as a sub_agent (flat = route candidates).
            by_handle: dict[str, str] = {}
            for edge in outs:
                handle = edge.get("sourceHandle") or ""
                by_handle[handle] = edge["target"]

            children: list[AgentNode] = []
            for idx, (_cond, _target_name) in enumerate(agent.conditions or []):
                handle = f"condition-{idx}"
                target_id = by_handle.get(handle)
                if not target_id:
                    continue
                branch = walk_branch(target_id)
                if branch:
                    children.append(branch)
            agent.sub_agents = children
            return [agent]

        if agent.model_type == "humanapproval":
            children = []
            for edge in outs:
                handle = edge.get("sourceHandle") or ""
                branch = walk_branch(edge["target"])
                if branch:
                    branch.extras["handle"] = handle
                    children.append(branch)
            agent.sub_agents = children
            return [agent]

        if agent.model_type == "delegator":
            # Flat fan-out from delegator → route candidates.
            children = []
            for edge in outs:
                branch = walk_branch(edge["target"])
                if branch:
                    children.append(branch)
            agent.sub_agents = children
            return [agent]

        # default: sequential continuation
        if not outs:
            return [agent]
        if len(outs) == 1:
            rest = walk_from(outs[0]["target"])
            return [agent, *rest]

        # Unexpected fan-out from default → treat as parallel list-of-lists.
        branches = []
        for edge in outs:
            branch_seq = walk_from(edge["target"])
            if branch_seq:
                branches.append(branch_seq)
        return [agent, branches] if branches else [agent]

    def walk_branch(node_id: str) -> AgentNode | None:
        """Walk a branch into a single AgentNode (possibly with nested sub_agents)."""
        seq = walk_from(node_id)
        if not seq:
            return None
        if len(seq) == 1 and isinstance(seq[0], AgentNode):
            return seq[0]
        # Sequential branch under parent: wrap as synthetic sequential holder
        # using nested list convention [[a,b,c]] on a passthrough node is awkward;
        # instead attach chain as sub_agents of the first agent when possible.
        first = seq[0]
        if isinstance(first, AgentNode) and all(isinstance(x, AgentNode) for x in seq):
            # Keep as linear list encoded via first.extras for lowerer.
            first.extras["sequential_tail"] = [
                x.model_dump() for x in seq[1:] if isinstance(x, AgentNode)
            ]
            return first
        if isinstance(first, AgentNode):
            return first
        return None

    roots: Structure = []
    for edge in first_edges:
        roots.extend(walk_from(edge["target"]))
    return roots


def load_canvas_file(path: str) -> Structure:
    import json
    from pathlib import Path

    canvas = json.loads(Path(path).read_text())
    return canvas_to_structure(canvas)
