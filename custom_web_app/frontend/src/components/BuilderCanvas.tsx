import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type MouseEvent,
} from "react";
import {
  Background,
  Controls,
  MiniMap,
  MarkerType,
  ReactFlow,
  ReactFlowProvider,
  addEdge,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type EdgeMouseHandler,
  type Node,
  type NodeMouseHandler,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { fetchAgentFields, fetchEventFields } from "../api/client";
import type {
  ActionCanvasNodeData,
  AgentCanvasNodeData,
  CanvasEdgeData,
  CanvasNodeData,
  EndCanvasNodeData,
  FieldInfo,
  HitlCanvasNodeData,
  RouterCanvasNodeData,
  StateSetCanvasNodeData,
  StartCanvasNodeData,
  WhileCanvasNodeData,
} from "../types";
import { createDefaultRouterRoutes } from "../types";
import { ActionFieldsPanel } from "./ActionFieldsPanel";
import { AddNodeMenu } from "./AddNodeMenu";
import { AgentFieldsPanel } from "./AgentFieldsPanel";
import { EdgeHoverProvider, useEdgeHover } from "./EdgeHoverContext";
import { HitlFieldsPanel } from "./HitlFieldsPanel";
import {
  createDefaultExternalIntegration,
  createDefaultInternalTarget,
} from "./hitl/hitlConfig";
import { DRAG_NODE_TYPE_KEY, type PaletteNodeType } from "./nodePalette";
import { edgeTypes } from "./edgeTypes";
import { nodeTypes } from "./nodeTypes";
import { RouterFieldsPanel } from "./RouterFieldsPanel";
import { StateSetFieldsPanel } from "./StateSetFieldsPanel";
import { WhileFieldsPanel } from "./WhileFieldsPanel";

const defaultEdgeOptions = {
  type: "deletable",
  animated: true,
  deletable: true,
  markerEnd: { type: MarkerType.ArrowClosed, color: "#0284c7" },
  style: { stroke: "#0284c7", strokeWidth: 2 },
};

function createStartNode(
  position: { x: number; y: number },
): Node<StartCanvasNodeData> {
  return {
    id: crypto.randomUUID(),
    type: "start",
    position,
    data: {
      nodeType: "start",
      label: "START",
    },
  };
}

function createEndNode(
  position: { x: number; y: number },
): Node<EndCanvasNodeData> {
  return {
    id: crypto.randomUUID(),
    type: "end",
    position,
    data: {
      nodeType: "end",
      label: "END",
    },
  };
}

function createAgentNode(
  position: { x: number; y: number },
  index: number,
): Node<AgentCanvasNodeData> {
  const defaultName = `agent_${index + 1}`;
  return {
    id: crypto.randomUUID(),
    type: "agent",
    position,
    data: {
      nodeType: "agent",
      label: defaultName,
      name: defaultName,
      fieldValues: { name: defaultName },
    },
  };
}

function createActionNode(
  position: { x: number; y: number },
  index: number,
): Node<ActionCanvasNodeData> {
  const defaultName = `action_${index + 1}`;
  return {
    id: crypto.randomUUID(),
    type: "action",
    position,
    data: {
      nodeType: "action",
      label: defaultName,
      name: defaultName,
      kind: "function",
      description: "Run a function or tool",
      source: "",
    },
  };
}

function createRouterNode(
  position: { x: number; y: number },
  index: number,
): Node<RouterCanvasNodeData> {
  const defaultName = index === 0 ? "review_plan" : `router_${index + 1}`;
  return {
    id: crypto.randomUUID(),
    type: "router",
    position,
    data: {
      nodeType: "router",
      label: defaultName,
      name: defaultName,
      routes: createDefaultRouterRoutes(),
    },
  };
}

function createWhileNode(
  position: { x: number; y: number },
  index: number,
): Node<WhileCanvasNodeData> {
  const defaultName = index === 0 ? "loop_until_done" : `while_${index + 1}`;
  return {
    id: crypto.randomUUID(),
    type: "while",
    position,
    data: {
      nodeType: "while",
      label: defaultName,
      name: defaultName,
      condition: "{{state.iteration}} < 5",
      maxIterations: 10,
    },
  };
}

function createHitlNode(
  position: { x: number; y: number },
  index: number,
): Node<HitlCanvasNodeData> {
  const defaultName = `hitl_${index + 1}`;
  return {
    id: crypto.randomUUID(),
    type: "hitl",
    position,
    data: {
      nodeType: "hitl",
      label: defaultName,
      name: defaultName,
      message: "",
      payload: "",
      responseType: "text",
      responseSchemaName: "Text",
      responseSchema: { type: "string" },
      choiceOptions: [],
      schemaText: "",
      targetSystem: "internal",
      internalTarget: createDefaultInternalTarget(),
      externalIntegration: createDefaultExternalIntegration(),
      interruptMode: "auto",
      interruptId: "auto",
      rerunOnResume: true,
      conditional: false,
      condition: "",
      routes: [],
      runtime: { status: "idle" },
    },
  };
}

function createInitialCanvas(): {
  nodes: Node<CanvasNodeData>[];
  edges: Edge<CanvasEdgeData>[];
} {
  const start = createStartNode({ x: 80, y: 200 });
  const agent = createAgentNode({ x: 320, y: 180 }, 0);
  const end = createEndNode({ x: 600, y: 200 });

  return {
    nodes: [start, agent, end],
    edges: [
      {
        id: crypto.randomUUID(),
        source: start.id,
        target: agent.id,
        ...defaultEdgeOptions,
      },
      {
        id: crypto.randomUUID(),
        source: agent.id,
        target: end.id,
        ...defaultEdgeOptions,
      },
    ],
  };
}

function createNodeByType(
  type: PaletteNodeType,
  position: { x: number; y: number },
  index: number,
): Node<CanvasNodeData> {
  switch (type) {
    case "start":
      return createStartNode(position);
    case "end":
      return createEndNode(position);
    case "agent":
      return createAgentNode(position, index);
    case "action":
      return createActionNode(position, index);
    case "router":
      return createRouterNode(position, index);
    case "while":
      return createWhileNode(position, index);
    case "hitl":
      return createHitlNode(position, index);
  }
}

function isAgentNode(
  node: Node<CanvasNodeData>,
): node is Node<AgentCanvasNodeData> {
  return node.data.nodeType === "agent";
}

function isActionNode(
  node: Node<CanvasNodeData>,
): node is Node<ActionCanvasNodeData> {
  return node.data.nodeType === "action";
}

function isRouterNode(
  node: Node<CanvasNodeData>,
): node is Node<RouterCanvasNodeData> {
  return node.data.nodeType === "router";
}

function isWhileNode(
  node: Node<CanvasNodeData>,
): node is Node<WhileCanvasNodeData> {
  return node.data.nodeType === "while";
}

function isStateSetNode(
  node: Node<CanvasNodeData>,
): node is Node<StateSetCanvasNodeData> {
  return node.data.nodeType === "state_set";
}

function isHitlNode(
  node: Node<CanvasNodeData>,
): node is Node<HitlCanvasNodeData> {
  return node.data.nodeType === "hitl";
}

function CanvasBuilder() {
  const wrapperRef = useRef<HTMLDivElement>(null);
  const { screenToFlowPosition, getNode, fitView } = useReactFlow();
  const { onEdgeHoverStart, onEdgeHoverEnd } = useEdgeHover();
  const [menuOpen, setMenuOpen] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [agentFields, setAgentFields] = useState<Record<string, FieldInfo> | null>(
    null,
  );
  const [eventFields, setEventFields] = useState<Record<string, FieldInfo> | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [initialCanvas] = useState(createInitialCanvas);
  const handlersAttachedRef = useRef(false);

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<CanvasNodeData>>(
    initialCanvas.nodes,
  );
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge<CanvasEdgeData>>(
    initialCanvas.edges,
  );

  useEffect(() => {
    let active = true;

    Promise.all([fetchAgentFields(), fetchEventFields()])
      .then(([agent, event]) => {
        if (!active) return;
        setAgentFields(agent);
        setEventFields(event);
      })
      .catch((err: Error) => {
        if (!active) return;
        setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const syncRouterEdges = useCallback(
    (nodeId: string, routes: RouterCanvasNodeData["routes"]) => {
      const validHandles = new Set(routes.map((route) => `route-${route.id}`));
      const routeById = new Map(routes.map((route) => [route.id, route]));

      setEdges((current) =>
        current
          .filter((edge) => {
            if (edge.source !== nodeId || !edge.sourceHandle) return true;
            return validHandles.has(edge.sourceHandle);
          })
          .map((edge) => {
            if (edge.source !== nodeId || !edge.sourceHandle?.startsWith("route-")) {
              return edge;
            }
            const routeId = edge.sourceHandle.replace("route-", "");
            const routeDef = routeById.get(routeId);
            if (!routeDef) return edge;
            return {
              ...edge,
              label: routeDef.route,
              data: { route: routeDef.route },
            };
          }),
      );
    },
    [setEdges],
  );

  const syncHitlEdges = useCallback(
    (nodeId: string, routes: HitlCanvasNodeData["routes"]) => {
      const validHandles = new Set(routes.map((route) => `route-${route.id}`));
      const routeById = new Map(routes.map((route) => [route.id, route]));

      setEdges((current) =>
        current
          .filter((edge) => {
            if (edge.source !== nodeId) return true;
            if (!edge.sourceHandle) return routes.length === 0;
            return validHandles.has(edge.sourceHandle);
          })
          .map((edge) => {
            if (edge.source !== nodeId || !edge.sourceHandle?.startsWith("route-")) {
              return edge;
            }
            const routeId = edge.sourceHandle.replace("route-", "");
            const routeDef = routeById.get(routeId);
            if (!routeDef) return edge;
            return {
              ...edge,
              label: routeDef.route,
              style: { stroke: "#14b8a6", strokeWidth: 2 },
              data: { route: routeDef.route },
            };
          }),
      );
    },
    [setEdges],
  );

  const deleteNode = useCallback(
    (nodeId: string) => {
      setNodes((current) => current.filter((node) => node.id !== nodeId));
      setEdges((current) =>
        current.filter((edge) => edge.source !== nodeId && edge.target !== nodeId),
      );
      setSelectedNodeId((current) => (current === nodeId ? null : current));
    },
    [setEdges, setNodes],
  );

  const attachNodeHandlers = useCallback(
    (nextNodes: Node<CanvasNodeData>[]) =>
      nextNodes.map((node) => {
        const withDelete = {
          ...node,
          data: {
            ...node.data,
            onDelete: () => deleteNode(node.id),
          },
        };

        if (withDelete.data.nodeType === "agent") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              onChange: (patch: Partial<AgentCanvasNodeData>) => {
                setNodes((current) =>
                  current.map((entry) =>
                    entry.id === node.id && entry.data.nodeType === "agent"
                      ? {
                          ...entry,
                          data: {
                            ...entry.data,
                            ...patch,
                            label: patch.name ?? entry.data.label,
                            name: patch.name ?? entry.data.name,
                            fieldValues:
                              patch.fieldValues ?? entry.data.fieldValues,
                          },
                        }
                      : entry,
                  ),
                );
              },
            },
          };
        }

        if (withDelete.data.nodeType === "router") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              onChange: (patch: Partial<RouterCanvasNodeData>) => {
                setNodes((current) =>
                  current.map((entry) =>
                    entry.id === node.id && entry.data.nodeType === "router"
                      ? {
                          ...entry,
                          data: {
                            ...entry.data,
                            ...patch,
                            label: patch.name ?? entry.data.label,
                            name: patch.name ?? entry.data.name,
                            routes: patch.routes ?? entry.data.routes,
                          },
                        }
                      : entry,
                  ),
                );
                if (patch.routes) {
                  syncRouterEdges(node.id, patch.routes);
                }
              },
            },
          };
        }

        if (withDelete.data.nodeType === "action") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              onChange: (
                patch: Partial<
                  Pick<
                    ActionCanvasNodeData,
                    "name" | "kind" | "description" | "source" | "label"
                  >
                >,
              ) => {
                setNodes((current) =>
                  current.map((entry) =>
                    entry.id === node.id && entry.data.nodeType === "action"
                      ? {
                          ...entry,
                          data: {
                            ...entry.data,
                            ...patch,
                            label: patch.name ?? patch.label ?? entry.data.label,
                            name: patch.name ?? entry.data.name,
                            kind: patch.kind ?? entry.data.kind,
                            description: patch.description ?? entry.data.description,
                            source: patch.source ?? entry.data.source,
                          },
                        }
                      : entry,
                  ),
                );
              },
            },
          };
        }

        if (withDelete.data.nodeType === "while") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              onChange: (
                patch: Partial<
                  Pick<
                    WhileCanvasNodeData,
                    "name" | "condition" | "maxIterations" | "label"
                  >
                >,
              ) => {
                setNodes((current) =>
                  current.map((entry) =>
                    entry.id === node.id && entry.data.nodeType === "while"
                      ? {
                          ...entry,
                          data: {
                            ...entry.data,
                            ...patch,
                            label: patch.name ?? patch.label ?? entry.data.label,
                            name: patch.name ?? entry.data.name,
                            condition: patch.condition ?? entry.data.condition,
                            maxIterations:
                              patch.maxIterations ?? entry.data.maxIterations,
                          },
                        }
                      : entry,
                  ),
                );
              },
            },
          };
        }

        if (withDelete.data.nodeType === "state_set") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              onChange: (
                patch: Partial<Pick<StateSetCanvasNodeData, "name" | "entries" | "label">>,
              ) => {
                setNodes((current) =>
                  current.map((entry) =>
                    entry.id === node.id && entry.data.nodeType === "state_set"
                      ? {
                          ...entry,
                          data: {
                            ...entry.data,
                            ...patch,
                            label: patch.name ?? patch.label ?? entry.data.label,
                            name: patch.name ?? entry.data.name,
                            entries: patch.entries ?? entry.data.entries,
                          },
                        }
                      : entry,
                  ),
                );
              },
            },
          };
        }

        if (withDelete.data.nodeType === "hitl") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              rerunOnResume: true,
              onChange: (patch: Partial<HitlCanvasNodeData>) => {
                setNodes((current) =>
                  current.map((entry) =>
                    entry.id === node.id && entry.data.nodeType === "hitl"
                      ? {
                          ...entry,
                          data: {
                            ...entry.data,
                            ...patch,
                            label: patch.name ?? patch.label ?? entry.data.label,
                            name: patch.name ?? entry.data.name,
                            routes: patch.routes ?? entry.data.routes,
                            rerunOnResume: true,
                          },
                        }
                      : entry,
                  ),
                );
                if (patch.routes) {
                  syncHitlEdges(node.id, patch.routes);
                }
              },
            },
          };
        }

        return withDelete;
      }),
    [deleteNode, setNodes, syncHitlEdges, syncRouterEdges],
  );

  useEffect(() => {
    if (handlersAttachedRef.current) return;
    handlersAttachedRef.current = true;
    setNodes((current) => attachNodeHandlers(current));
  }, [attachNodeHandlers, setNodes]);

  const getSpawnPosition = useCallback(() => {
    const bounds = wrapperRef.current?.getBoundingClientRect();
    const center = bounds
      ? screenToFlowPosition({
          x: bounds.left + bounds.width / 2,
          y: bounds.top + bounds.height / 2,
        })
      : { x: 0, y: 0 };
    const offset = nodes.length * 36;
    return { x: center.x - 70 + offset, y: center.y - 40 + offset };
  }, [nodes.length, screenToFlowPosition]);

  const addNodeAt = useCallback(
    (type: PaletteNodeType, position: { x: number; y: number }) => {
      const node = createNodeByType(type, position, nodes.length);
      setNodes((current) => attachNodeHandlers([...current, node]));
    },
    [attachNodeHandlers, nodes.length, setNodes],
  );

  const addNodeByType = useCallback(
    (type: PaletteNodeType) => {
      addNodeAt(type, getSpawnPosition());
    },
    [addNodeAt, getSpawnPosition],
  );

  const addLoopExample = useCallback(() => {
    const y = Math.max(0, ...nodes.map((node) => node.position.y + (node.measured?.height ?? 160))) + 240;
    const start = createStartNode({ x: 80, y: y + 20 });
    const loop = createWhileNode({ x: 320, y }, 0);
    const agent = createAgentNode({ x: 720, y }, nodes.length);
    const end = createEndNode({ x: 720, y: y + 240 });
    const exampleNodes: Node<CanvasNodeData>[] = [start, loop, agent, end];
    const connections = [
      { source: start.id, target: loop.id },
      { source: loop.id, sourceHandle: "body", target: agent.id, label: "body" },
      { source: agent.id, target: loop.id, data: { loop: true } },
      { source: loop.id, sourceHandle: "exit", target: end.id, label: "exit" },
    ];
    setNodes((current) => [...current, ...attachNodeHandlers(exampleNodes)]);
    setEdges((current) => [...current, ...connections.map((connection) => ({
      ...defaultEdgeOptions,
      ...connection,
      id: crypto.randomUUID(),
    }))]);
    setMenuOpen(false);
    requestAnimationFrame(() => {
      void fitView({ nodes: exampleNodes, padding: 0.3, duration: 400 });
    });
  }, [nodes, setNodes, setEdges, attachNodeHandlers, fitView]);

  const onDragOver = useCallback((event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (event: DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      const nodeType = (event.dataTransfer.getData(DRAG_NODE_TYPE_KEY) ||
        event.dataTransfer.getData("text/plain")) as PaletteNodeType;
      if (!nodeType) return;

      const position = screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      });
      addNodeAt(nodeType, { x: position.x - 70, y: position.y - 40 });
      setMenuOpen(false);
    },
    [addNodeAt, screenToFlowPosition],
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      const rawSource = connection.source ? getNode(connection.source) : undefined;
      const sourceNode =
        rawSource && rawSource.data.nodeType === "router"
          ? (rawSource as Node<RouterCanvasNodeData>)
          : null;
      const hitlSource =
        rawSource && rawSource.data.nodeType === "hitl"
          ? (rawSource as Node<HitlCanvasNodeData>)
          : null;
      const whileSource =
        rawSource && rawSource.data.nodeType === "while"
          ? (rawSource as Node<WhileCanvasNodeData>)
          : null;

      let route: string | undefined;
      let label: string | undefined;
      let style = defaultEdgeOptions.style;

      if (sourceNode && connection.sourceHandle?.startsWith("route-")) {
        const routeId = connection.sourceHandle.replace("route-", "");
        const routeDef = sourceNode.data.routes.find(
          (entry) => entry.id === routeId,
        );
        route = routeDef?.route;
        label = route;
        style = { stroke: "#a855f7", strokeWidth: 2 };
      } else if (hitlSource && connection.sourceHandle?.startsWith("route-")) {
        const routeId = connection.sourceHandle.replace("route-", "");
        const routeDef = hitlSource.data.routes.find(
          (entry) => entry.id === routeId,
        );
        route = routeDef?.route;
        label = route;
        style = { stroke: "#14b8a6", strokeWidth: 2 };
      } else if (
        whileSource &&
        (connection.sourceHandle === "body" || connection.sourceHandle === "exit")
      ) {
        route = connection.sourceHandle;
        label = route;
        style = { stroke: "#06b6d4", strokeWidth: 2 };
      }

      setEdges((current) => {
        // A return edge closes a path from its target back to its source.
        const pending = [connection.target];
        const visited = new Set<string>();
        while (pending.length) {
          const nodeId = pending.pop()!;
          if (visited.has(nodeId)) continue;
          visited.add(nodeId);
          current.filter((edge) => edge.source === nodeId)
            .forEach((edge) => pending.push(edge.target));
        }
        const loop = visited.has(connection.source);
        return addEdge(
          {
            ...connection,
            ...defaultEdgeOptions,
            label,
            style,
            data: { route, loop },
          },
          current,
        );
      });
    },
    [getNode, setEdges],
  );

  const onNodeDoubleClick: NodeMouseHandler<Node<CanvasNodeData>> = useCallback(
    (_event, node) => {
      if (
        node.data.nodeType === "agent" ||
        node.data.nodeType === "action" ||
        node.data.nodeType === "state_set" ||
        node.data.nodeType === "router" ||
        node.data.nodeType === "while" ||
        node.data.nodeType === "hitl"
      ) {
        setSelectedNodeId(node.id);
        setMenuOpen(false);
      }
    },
    [],
  );

  const selectedNode = useMemo(
    () => nodes.find((entry) => entry.id === selectedNodeId) ?? null,
    [nodes, selectedNodeId],
  );

  const selectedAgentNode =
    selectedNode && isAgentNode(selectedNode) ? selectedNode : null;
  const selectedActionNode =
    selectedNode && isActionNode(selectedNode) ? selectedNode : null;
  const selectedRouterNode =
    selectedNode && isRouterNode(selectedNode) ? selectedNode : null;
  const selectedWhileNode =
    selectedNode && isWhileNode(selectedNode) ? selectedNode : null;
  const selectedStateSetNode =
    selectedNode && isStateSetNode(selectedNode) ? selectedNode : null;
  const selectedHitlNode =
    selectedNode && isHitlNode(selectedNode) ? selectedNode : null;

  const updateSelectedField = useCallback(
    (fieldName: string, value: string) => {
      if (!selectedAgentNode) return;

      const nextValues = {
        ...selectedAgentNode.data.fieldValues,
        [fieldName]: value,
      };

      selectedAgentNode.data.onChange?.({
        fieldValues: nextValues,
        ...(fieldName === "name" ? { name: value } : {}),
      });
    },
    [selectedAgentNode],
  );

  const updateSelectedRouter = useCallback(
    (patch: Partial<RouterCanvasNodeData>) => {
      selectedRouterNode?.data.onChange?.(patch);
    },
    [selectedRouterNode],
  );

  const updateSelectedAction = useCallback(
    (
      patch: Partial<
        Pick<ActionCanvasNodeData, "name" | "kind" | "description" | "source" | "label">
      >,
    ) => {
      selectedActionNode?.data.onChange?.(patch);
    },
    [selectedActionNode],
  );

  const updateSelectedWhile = useCallback(
    (
      patch: Partial<
        Pick<WhileCanvasNodeData, "name" | "condition" | "maxIterations" | "label">
      >,
    ) => {
      selectedWhileNode?.data.onChange?.(patch);
    },
    [selectedWhileNode],
  );

  const updateSelectedStateSet = useCallback(
    (
      patch: Partial<Pick<StateSetCanvasNodeData, "name" | "entries" | "label">>,
    ) => {
      selectedStateSetNode?.data.onChange?.(patch);
    },
    [selectedStateSetNode],
  );

  const updateSelectedHitl = useCallback(
    (patch: Partial<HitlCanvasNodeData>) => {
      selectedHitlNode?.data.onChange?.(patch);
    },
    [selectedHitlNode],
  );

  const onPaneClick = useCallback(() => {
    setMenuOpen(false);
    setSelectedNodeId(null);
  }, []);

  const onEdgeMouseEnter: EdgeMouseHandler<Edge<CanvasEdgeData>> = useCallback(
    (_event, edge) => {
      onEdgeHoverStart(edge.id);
    },
    [onEdgeHoverStart],
  );

  const onEdgeMouseLeave: EdgeMouseHandler<Edge<CanvasEdgeData>> = useCallback(
    (_event, edge) => {
      onEdgeHoverEnd(edge.id);
    },
    [onEdgeHoverEnd],
  );

  const onAddButtonClick = useCallback((event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    setMenuOpen((open) => !open);
  }, []);

  const statusText = useMemo(() => {
    if (loading) return "Loading model fields…";
    if (error) return error;
    return `${nodes.length} node${nodes.length === 1 ? "" : "s"} · ${edges.length} edge${edges.length === 1 ? "" : "s"}`;
  }, [edges.length, error, loading, nodes.length]);

  return (
    <div className="canvas-shell">
      <header className="canvas-toolbar">
        <div>
          <h1>Workflow canvas</h1>
          <p>Click + then drag a node onto the canvas, or click to add at center.</p>
        </div>

        <div className="canvas-toolbar__actions">
          <button type="button" className="canvas-toolbar__link" onClick={addLoopExample}>
            ↻ Add loop example
          </button>
          <a className="canvas-toolbar__link" href="/explorer/resume.html">
            Resume demo
          </a>
          <span
            className={
              error
                ? "canvas-toolbar__status canvas-toolbar__status--error"
                : "canvas-toolbar__status"
            }
          >
            {statusText}
          </span>

          <div className="canvas-toolbar__add">
            <AddNodeMenu
              open={menuOpen}
              onClose={() => setMenuOpen(false)}
              onAdd={addNodeByType}
            />
            <button
              type="button"
              className="canvas-toolbar__add-button"
              aria-label="Add node"
              aria-expanded={menuOpen}
              onClick={onAddButtonClick}
              disabled={loading || !!error}
            >
              +
            </button>
          </div>
        </div>
      </header>

      <div
        className="canvas-stage"
        ref={wrapperRef}
        onDragOver={onDragOver}
        onDrop={onDrop}
      >
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onPaneClick={onPaneClick}
            onEdgeMouseEnter={onEdgeMouseEnter}
            onEdgeMouseLeave={onEdgeMouseLeave}
            onNodeDoubleClick={onNodeDoubleClick}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            defaultEdgeOptions={defaultEdgeOptions}
            deleteKeyCode={["Delete", "Backspace"]}
            elementsSelectable
            connectOnClick={false}
            fitView={nodes.length > 0}
            minZoom={0.25}
            colorMode="light"
            proOptions={{ hideAttribution: true }}
          >
            <Background gap={20} color="#cbd5e1" />
            <MiniMap
              nodeColor={(node) => {
                if (node.type === "action") return "#f97316";
                if (node.type === "router") return "#a855f7";
                if (node.type === "while") return "#06b6d4";
                if (node.type === "hitl") return "#14b8a6";
                if (node.type === "state_set") return "#f59e0b";
                if (node.type === "start") return "#22c55e";
                if (node.type === "end") return "#f43f5e";
                return "#6366f1";
              }}
              maskColor="rgba(241, 245, 249, 0.72)"
            />
            <Controls showInteractive={false} />
          </ReactFlow>

          {selectedAgentNode && agentFields ? (
            <AgentFieldsPanel
              nodeName={selectedAgentNode.data.name}
              fields={agentFields}
              values={selectedAgentNode.data.fieldValues}
              onChange={updateSelectedField}
              onClose={() => setSelectedNodeId(null)}
            />
          ) : null}

          {selectedActionNode ? (
            <ActionFieldsPanel
              node={selectedActionNode.data}
              onChange={updateSelectedAction}
              onClose={() => setSelectedNodeId(null)}
            />
          ) : null}

          {selectedWhileNode ? (
            <WhileFieldsPanel
              node={selectedWhileNode.data}
              onChange={updateSelectedWhile}
              onClose={() => setSelectedNodeId(null)}
            />
          ) : null}

          {selectedRouterNode && eventFields ? (
            <RouterFieldsPanel
              node={selectedRouterNode.data}
              eventFields={eventFields}
              onChange={updateSelectedRouter}
              onClose={() => setSelectedNodeId(null)}
            />
          ) : null}

          {selectedStateSetNode ? (
            <StateSetFieldsPanel
              node={selectedStateSetNode.data}
              onChange={updateSelectedStateSet}
              onClose={() => setSelectedNodeId(null)}
            />
          ) : null}

          {selectedHitlNode ? (
            <HitlFieldsPanel
              node={selectedHitlNode.data}
              onChange={updateSelectedHitl}
              onClose={() => setSelectedNodeId(null)}
            />
          ) : null}
      </div>
    </div>
  );
}

export function BuilderCanvas() {
  return (
    <ReactFlowProvider>
      <EdgeHoverProvider>
        <CanvasBuilder />
      </EdgeHoverProvider>
    </ReactFlowProvider>
  );
}
