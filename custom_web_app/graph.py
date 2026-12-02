"""Convert ADK model metadata and agent graphs into React Flow payloads."""

from __future__ import annotations

from typing import Any

from google.adk.apps.app import App
from google.adk.cli.utils.agent_loader import AgentLoader
from google.adk.cli.utils.graph_serialization import serialize_agent

from .model_fields import ADK_MODELS
from .model_fields import serialize_field_info
from jev_research_suite.decision import config_from_template
from jev_research_suite.simulated_tools import tool_execution_mode, tool_prompt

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
    "decision": "#ef4444",
    "classifier": "#0f766e",
    "while": "#06b6d4",
    "join": "#a855f7",
    "node": "#64748b",
}

MODEL_ORDER = ("agent", "workflow", "event")

DECISION_ROUTES = {
    "decision_input_guardrails": ("pass", "general_support_service"),
    "decision_intent_router": (
        "transaction_query", "transaction_execute", "products_info", "document_task",
        "general_support_service", "human_review", "none",
    ),
    "decision_tool_response": ("pass", "retry", "review", "block"),
    "decision_tool_output_validation": ("pass", "retry", "review", "block"),
    "decision_answer_validation": ("pass", "retry", "review", "block"),
    "jev_policy_action": ("pass", "retry", "review", "block"),
    "decision_progress_gate": ("continue", "replan", "complete", "review"),
    "decision_result_gate": ("accept", "retry", "replan", "review", "block"),
    "decision_memory_gate": ("save", "skip", "review"),
}


def _decision_template_for_node(name: str) -> str:
  suffix = name.removeprefix("decision_")
  return {
      "input_guardrails": "input_guardrails",
      "intent_router": "intent_routing",
      "tool_response": "tool_response",
      "tool_output_validation": "tool_output_validation",
      "answer_validation": "answer_validation",
      "progress_gate": "long_horizon_progress",
      "result_gate": "long_horizon_result",
      "memory_gate": "long_horizon_memory",
  }.get(suffix, "tool_response")


def _decision_data(name: str, routes: tuple[str, ...]) -> dict[str, Any]:
  config = config_from_template(_decision_template_for_node(name))
  all_routes = tuple(dict.fromkeys((*routes, config.default_route, config.failure_route)))
  return {
      "name": name,
      "provider": "jev",
      "templateId": config.template_id,
      "templateVersion": config.template_version,
      "isForked": False,
      "builderNotes": "",
      "stateMappings": [
          {
              "id": f"{name}:state:{index}",
              "alias": mapping.alias,
              "source": mapping.source,
              "required": mapping.required,
              "source_type": mapping.source_type,
              "node_id": mapping.node_id,
              "output_key": mapping.output_key,
              "field_path": mapping.field_path,
          }
          for index, mapping in enumerate(config.state_mappings)
      ],
      "questions": [question.model_dump() for question in config.questions],
      "policyRules": [
          {
              "id": rule.id,
              "match": rule.match,
              "route": rule.route,
              "predicates": [
                  {"id": f"{name}:{rule.id}:{index}", **predicate.model_dump()}
                  for index, predicate in enumerate(rule.predicates)
              ],
          }
          for rule in config.policy_rules
      ],
      "defaultRoute": config.default_route,
      "failureRoute": config.failure_route,
      "model": config.model,
      "timeoutSeconds": config.timeout_seconds,
      "testFixtures": [fixture.model_dump() for fixture in config.test_fixtures],
      "routes": [
          {"id": f"{name}:{route}", "route": route, "label": route}
          for route in all_routes
      ],
  }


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
    raw_type = str(node.get("type", "node"))
    name = str(node.get("name", "")).lower()
    if raw_type == "node" and (
        name in {
            "openai_approval_adjudicator",
            "gemini_outcome_verifier",
            "openai_recovery_selector",
        }
        or "classifier" in node
        or name.startswith("classifier_")
    ):
      return "classifier"
    # FunctionNodes named with the decision convention are first-class
    # semantic gates in the canvas, while remaining ordinary ADK2 nodes at
    # runtime. This keeps the backend architecture stable and gives builders
    # an explicit policy layer in the visual graph.
    if raw_type == "function" and (
        name.startswith("decision_")
        or name.startswith("jev_")
        or name in {"intent_router", "validate"}
    ):
      return "decision"
    return raw_type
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
    decision_routes = DECISION_ROUTES.get(name, ()) if node_type == "decision" else ()
    decision_data = _decision_data(name, decision_routes) if node_type == "decision" else {}
    details = raw_node if isinstance(raw_node, dict) else {"name": name}
    if node_type == "classifier":
      from classifier_builder.core import config_from_serialized
      decision_data = {"classifierConfig": config_from_serialized(details)}
      question = decision_data["classifierConfig"]["question"]
      labels = list(question["criteria"]) if question["type"] == "choice" else ["true", "false"]
      decision_data["routes"] = [{"id": f"{name}:{label}", "route": label, "label": label} for label in labels]
    if node_type in {"function", "tool", "action"}:
      details = {
          **details,
          "output_key": name,
          "system_prompt": tool_prompt(name),
          "simulation_mode": tool_execution_mode(name),
      }
    nodes.append({
        "id": node_id,
        "type": "adkWorkflow",
        "position": {"x": x_offset + index * spacing_x, "y": y_offset},
        "data": {
            "label": name,
            "nodeType": node_type,
            "color": NODE_TYPE_COLORS.get(node_type, NODE_TYPE_COLORS["node"]),
            "details": details,
            **decision_data,
        },
    })

  for index, raw_edge in enumerate(raw_edges):
    source_name = _node_name(raw_edge.get("from_node"))
    target_name = _node_name(raw_edge.get("to_node"))
    source_id = f"{prefix}:{source_name}"
    target_id = f"{prefix}:{target_name}"
    route = raw_edge.get("route")
    label = str(route).lower() if isinstance(route, bool) else str(route) if route is not None else None
    edges.append({
        "id": f"{prefix}:edge:{index}:{source_id}->{target_id}",
        "source": source_id,
        "target": target_id,
        "label": label,
        "type": "smoothstep",
        "animated": _node_type(raw_edge.get("from_node")) != "start",
    })


def _agent_to_react_flow(agent_data: dict[str, Any], agent_name: str) -> dict[str, Any]:
  """Convert serialized agent/workflow data into React Flow nodes and edges."""
  nodes: list[dict[str, Any]] = []
  edges: list[dict[str, Any]] = []

  root_type = agent_data.get("type")
  if not root_type:
    # Serialized native ADK Agents do not carry the workflow ``type`` field;
    # their model/instruction/sub_agents shape is the reliable discriminator.
    root_type = "agent" if any(
        key in agent_data for key in ("model", "instruction", "sub_agents")
    ) else "workflow"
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
        "nodes": [node for node in nodes if node["id"] != root_id] if agent_name in {"simple_classifier", "image_intake"} else nodes,
        "edges": edges,
    }

  # Native ADK Agent trees (the pattern used by Atenxion's Intent Router
  # Agent) are serialized through ``sub_agents`` rather than workflow edges.
  # Render the tree explicitly so the explorer shows the real router Agent and
  # its specialist Agent nodes instead of displaying only the root.
  sub_agents = agent_data.get("sub_agents")
  if isinstance(sub_agents, list):
    def append_agent_tree(agent: dict[str, Any], parent_id: str, depth: int, index: int) -> None:
      child_name = str(agent.get("name") or f"agent-{depth}-{index}")
      child_id = f"{root_name}:{child_name}"
      if not any(item["id"] == child_id for item in nodes):
        child_type = "agent"
        nodes.append({
            "id": child_id,
            "type": "adkWorkflow",
            "position": {"x": index * 280, "y": 180 + depth * 180},
            "data": {
                "label": child_name,
                "nodeType": child_type,
                "color": NODE_TYPE_COLORS[child_type],
                "details": agent,
            },
        })
      edges.append({
          "id": f"agent-tree:{parent_id}->{child_id}",
          "source": parent_id,
          "target": child_id,
          "type": "smoothstep",
          "animated": True,
      })
      children = agent.get("sub_agents")
      if isinstance(children, list):
        for child_index, child in enumerate(children):
          if isinstance(child, dict):
            append_agent_tree(child, child_id, depth + 1, child_index)

    for child_index, child in enumerate(sub_agents):
      if isinstance(child, dict):
        append_agent_tree(child, root_id, 0, child_index)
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


def agent_to_react_flow(agent_data: dict[str, Any], agent_name: str) -> dict[str, Any]:
  from .showcase import present_graph
  return present_graph(_agent_to_react_flow(agent_data, agent_name), agent_name)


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
  from .native_runtime import validate_native_root
  validate_native_root(root)
  serialized = serialize_agent(root)
  return agent_to_react_flow(serialized, agent_name)
