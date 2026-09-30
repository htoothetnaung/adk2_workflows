"""Convert ADK model metadata and agent graphs into React Flow payloads."""

from __future__ import annotations

from typing import Any

from google.adk.apps.app import App
from google.adk.cli.utils.agent_loader import AgentLoader
from google.adk.cli.utils.graph_serialization import serialize_agent

from .model_fields import ADK_MODELS
from .model_fields import serialize_field_info

MODEL_COLORS = {
    "agent": "#6366f1",
    "workflow": "#06b6d4",
    "event": "#f59e0b",
}

NODE_TYPE_COLORS = {
    "start": "#94a3b8",
    "end": "#f43f5e",
    "agent": "#6366f1",
    "workflow": "#06b6d4",
    "function": "#22c55e",
    "tool": "#f97316",
    "action": "#f97316",
    "while": "#06b6d4",
    "join": "#a855f7",
    "node": "#64748b",
}

MODEL_ORDER = ("agent", "workflow", "event")


def _node_name(node: Any) -> str:
  if isinstance(node, str):
    return node
  if isinstance(node, dict):
    return str(node.get("name", "unknown"))
  return str(node)


def _node_type(node: Any) -> str:
  if isinstance(node, str):
    if node in {"START", "__START__"}:
      return "start"
    if node in {"END", "__END__"}:
      return "end"
    return "node"
  if isinstance(node, dict):
    return str(node.get("type", "node"))
  return "node"


def model_fields_to_react_flow() -> dict[str, Any]:
  """Build a React Flow graph from ADK model field metadata."""
  nodes: list[dict[str, Any]] = []
  edges: list[dict[str, Any]] = []

  model_x = 0
  field_y_offset = 140

  for model_key in MODEL_ORDER:
    model = ADK_MODELS[model_key]
    color = MODEL_COLORS[model_key]
    model_node_id = f"model:{model_key}"

    nodes.append({
        "id": model_node_id,
        "type": "adkModel",
        "position": {"x": model_x, "y": 0},
        "data": {
            "label": model.__name__,
            "modelKey": model_key,
            "kind": "model",
            "fieldCount": len(model.model_fields),
            "color": color,
        },
    })

    field_names = list(model.model_fields.keys())
    columns = 3
    for index, (field_name, field) in enumerate(model.model_fields.items()):
      field_id = f"field:{model_key}:{field_name}"
      col = index % columns
      row = index // columns
      nodes.append({
          "id": field_id,
          "type": "adkField",
          "position": {
              "x": model_x + (col - 1) * 220,
              "y": field_y_offset + row * 110,
          },
          "data": {
              "label": field_name,
              "kind": "field",
              "modelKey": model_key,
              "color": color,
              "field": serialize_field_info(field_name, field),
          },
      })
      edges.append({
          "id": f"edge:{model_node_id}->{field_id}",
          "source": model_node_id,
          "target": field_id,
          "type": "smoothstep",
          "animated": False,
      })

    model_x += 760

  return {"nodes": nodes, "edges": edges}


def _append_graph_nodes(
    graph: dict[str, Any],
    *,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    prefix: str,
    x_offset: float,
    y_offset: float,
) -> None:
  raw_nodes = graph.get("nodes") or []
  raw_edges = graph.get("edges") or []

  spacing_x = 260
  for index, raw_node in enumerate(raw_nodes):
    name = _node_name(raw_node)
    node_id = f"{prefix}:{name}"
    node_type = _node_type(raw_node)
    nodes.append({
        "id": node_id,
        "type": "adkWorkflow",
        "position": {"x": x_offset + index * spacing_x, "y": y_offset},
        "data": {
            "label": name,
            "nodeType": node_type,
            "color": NODE_TYPE_COLORS.get(node_type, NODE_TYPE_COLORS["node"]),
            "details": raw_node if isinstance(raw_node, dict) else {"name": name},
        },
    })

  for index, raw_edge in enumerate(raw_edges):
    source_name = _node_name(raw_edge.get("from_node"))
    target_name = _node_name(raw_edge.get("to_node"))
    source_id = f"{prefix}:{source_name}"
    target_id = f"{prefix}:{target_name}"
    route = raw_edge.get("route")
    label = str(route) if route is not None else None
    edges.append({
        "id": f"{prefix}:edge:{index}:{source_id}->{target_id}",
        "source": source_id,
        "target": target_id,
        "label": label,
        "type": "smoothstep",
        "animated": _node_type(raw_edge.get("from_node")) != "start",
    })


def agent_to_react_flow(agent_data: dict[str, Any], agent_name: str) -> dict[str, Any]:
  """Convert serialized agent/workflow data into React Flow nodes and edges."""
  nodes: list[dict[str, Any]] = []
  edges: list[dict[str, Any]] = []

  root_type = agent_data.get("type", "workflow")
  root_name = agent_data.get("name", agent_name)
  root_id = f"agent:{root_name}"

  nodes.append({
      "id": root_id,
      "type": "adkWorkflow",
      "position": {"x": 0, "y": 0},
      "data": {
          "label": root_name,
          "nodeType": root_type,
          "color": NODE_TYPE_COLORS.get(root_type, NODE_TYPE_COLORS["workflow"]),
          "details": {
              "name": root_name,
              "description": agent_data.get("description", ""),
              "type": root_type,
          },
      },
  })

  graph = agent_data.get("graph")
  if isinstance(graph, dict) and graph.get("nodes"):
    _append_graph_nodes(
        graph,
        nodes=nodes,
        edges=edges,
        prefix=root_name,
        x_offset=0,
        y_offset=140,
    )
    return {
        "agentName": agent_name,
        "rootName": root_name,
        "nodes": nodes,
        "edges": edges,
    }

  # Fallback: linearize declared workflow edges when compiled graph is absent.
  y = 140
  previous_id = root_id
  for edge_index, edge_item in enumerate(agent_data.get("edges") or []):
    if not isinstance(edge_item, list):
      continue
    for step_index, step in enumerate(edge_item):
      if isinstance(step, str) and step == "START":
        continue
      if isinstance(step, dict) and step.get("type") == "function":
        node_id = f"{root_name}:{step['name']}"
        node_type = "function"
        label = step["name"]
        details = step
      elif isinstance(step, dict):
        node_id = f"{root_name}:{step.get('name', f'step-{edge_index}-{step_index}')}"
        node_type = step.get("type", "agent")
        label = step.get("name", node_id)
        details = step
      else:
        continue

      if any(node["id"] == node_id for node in nodes):
        target_id = node_id
      else:
        target_id = node_id
        nodes.append({
            "id": node_id,
            "type": "adkWorkflow",
            "position": {"x": step_index * 260, "y": y},
            "data": {
                "label": label,
                "nodeType": node_type,
                "color": NODE_TYPE_COLORS.get(
                    node_type, NODE_TYPE_COLORS["node"]
                ),
                "details": details,
            },
        })

      edges.append({
          "id": f"fallback:{edge_index}:{previous_id}->{target_id}",
          "source": previous_id,
          "target": target_id,
          "type": "smoothstep",
      })
      previous_id = target_id
    y += 160

  return {
      "agentName": agent_name,
      "rootName": root_name,
      "nodes": nodes,
      "edges": edges,
  }


def list_loadable_agents(agents_dir: str) -> list[str]:
  loader = AgentLoader(agents_dir)
  agents: list[str] = []
  for name in loader.list_agents():
    if name.startswith(".") or name == "custom_web_app":
      continue
    try:
      loader.load_agent(name)
      agents.append(name)
    except Exception:
      continue
  return sorted(agents)


def _unwrap_root(loaded: Any) -> Any:
  if isinstance(loaded, App):
    return loaded.root_agent
  return loaded


def load_agent_graph(agents_dir: str, agent_name: str) -> dict[str, Any]:
  loader = AgentLoader(agents_dir)
  root = _unwrap_root(loader.load_agent(agent_name))
  serialized = serialize_agent(root)
  return agent_to_react_flow(serialized, agent_name)


