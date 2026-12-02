import {
  Component,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type ErrorInfo,
  type MouseEvent,
  type ReactNode,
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
  useNodesInitialized,
  useReactFlow,
  type Connection,
  type Edge,
  type EdgeMouseHandler,
  type Node,
  type NodeMouseHandler,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { fetchAgentFields, fetchAgentGraph, fetchEventFields, compileClassifierGraph, compileImageGraph, isProblemWorkflow, type BackendGraph, type InnovationConfig, type ProblemConfig, type ImageFieldVerificationConfig } from "../api/client";
import { classifierRoutes, defaultClassifierConfig, type ClassifierConfig } from "../classifierTypes";
import { ShowcaseOverview } from "./ShowcaseOverview";
import { ImageFieldVerificationControls } from "./ImageFieldVerificationControls";
import { InnovationControls } from "./InnovationControls";
import { ProblemWorkflowControls } from "./ProblemWorkflowControls";
import type {
  ActionCanvasNodeData,
  AgentCanvasNodeData,
  CanvasEdgeData,
  CanvasNodeData,
  DecisionCanvasNodeData,
  ClassifierCanvasNodeData,
  DecisionOutputSource,
  EndCanvasNodeData,
  FieldInfo,
  HitlCanvasNodeData,
  RouterCanvasNodeData,
  StateSetCanvasNodeData,
  StartCanvasNodeData,
  WhileCanvasNodeData,
} from "../types";
import { createDefaultDecisionConfig, createDefaultRouterRoutes } from "../types";
import { ActionFieldsPanel } from "./ActionFieldsPanel";
import { AddNodeMenu } from "./AddNodeMenu";
import { AgentFieldsPanel } from "./AgentFieldsPanel";
import { DecisionFieldsPanel } from "./DecisionFieldsPanel";
import { ClassifierFieldsPanel } from "./ClassifierFieldsPanel";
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
import { AgentChatDrawer } from "./AgentChatDrawer";
import { BrowserBenchmarkPanel } from "./BrowserBenchmarkPanel";
import { StandupDraftPanel } from "./StandupDraftPanel";
import type { BrowserConfig } from "../api/browserBenchmark";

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
      fieldValues: {
        name: defaultName,
        model: "gpt-6-luna",
        mode: "Chat",
        description: "AI Assistant Agent",
        instruction: "Describe this agent's role, scope, and response style.",
        output_key: defaultName,
        suggested_questions: "false",
        reasoning_effort: "Low",
        max_output_tokens: "4096",
      },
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
      outputKey: defaultName,
      systemPrompt: "",
      simulationMode: "function",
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

function createDecisionNode(
  position: { x: number; y: number },
  index: number,
): Node<DecisionCanvasNodeData> {
  const config = createDefaultDecisionConfig(`decision_${index + 1}`);
  return {
    id: crypto.randomUUID(),
    type: "decision",
    position,
    data: { nodeType: "decision", ...config },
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

const RESEARCH_DRAFT_KEY = "atenxion-adk2-jev-research-draft-v1";

function loadCanvasContext(): {backendAgent: string; appliedClassifierConfig?: ClassifierConfig; innovationConfig?: InnovationConfig; problemConfig?: ProblemConfig; browserConfig?: BrowserConfig; fieldVerificationConfig?: ImageFieldVerificationConfig} {
  try {
    const saved = JSON.parse(window.localStorage.getItem(RESEARCH_DRAFT_KEY) ?? "null");
    const previous = saved?.backendAgent ?? "problem_opinionated";
    return {backendAgent: ["image_intake", "image_field_verification", "browser_decision_benchmark"].includes(previous) || isProblemWorkflow(previous) ? previous : "problem_opinionated",
      appliedClassifierConfig: saved?.appliedClassifierConfig, innovationConfig: saved?.innovationConfig, problemConfig: saved?.problemConfig, browserConfig: saved?.browserConfig, fieldVerificationConfig: saved?.fieldVerificationConfig};
  } catch { return {backendAgent: "problem_opinionated"}; }
}

function createClassifierNode(position: {x: number; y: number}, index: number): Node<ClassifierCanvasNodeData> {
  const config = defaultClassifierConfig(`classifier_${index + 1}`);
  return {id: crypto.randomUUID(), type: "classifier", position, data: {nodeType: "classifier", name: config.name,
    label: config.name, classifierConfig: config, routes: classifierRoutes(config)}};
}

function stringFieldValues(details: unknown): Record<string, string> {
  if (!details || typeof details !== "object" || Array.isArray(details)) return {};
  return Object.fromEntries(
    Object.entries(details)
      .filter(([, value]) => ["string", "number", "boolean"].includes(typeof value))
      .map(([key, value]) => [key, String(value)]),
  );
}

/** Bring serialized ADK2 nodes up to the editable canvas data contract. */
function normalizeCanvasNodeData(data: Record<string, unknown>): CanvasNodeData {
  const nodeType = typeof data.nodeType === "string" ? data.nodeType : "node";
  const label = typeof data.label === "string" ? data.label : "ADK node";
  const details = data.details;

  if (nodeType === "classifier") {
    const raw = details && typeof details === "object" ? details as Record<string, unknown> : {};
    const config = (data.classifierConfig ?? { ...defaultClassifierConfig(label),
      question: raw.question ?? defaultClassifierConfig(label).question, answer_key: raw.answer_key ?? null }) as ClassifierConfig;
    return { ...data, nodeType: "classifier", name: config.name, label: config.name,
      classifierConfig: config, routes: classifierRoutes(config) } as ClassifierCanvasNodeData;
  }

  if (nodeType === "agent") {
    const existingValues = data.fieldValues;
    return {
      ...data,
      nodeType: "agent",
      label,
      name: typeof data.name === "string" ? data.name : label,
      fieldValues:
        existingValues && typeof existingValues === "object" && !Array.isArray(existingValues)
          ? {
              model: "gpt-6-luna",
              mode: "Chat",
              description: "AI Assistant Agent",
              output_key: typeof data.name === "string" ? data.name : label,
              suggested_questions: "false",
              reasoning_effort: "Low",
              max_output_tokens: "4096",
              ...Object.fromEntries(Object.entries(existingValues).map(([key, value]) => [key, String(value ?? "")])) ,
            }
          : {
              model: "gpt-6-luna",
              mode: "Chat",
              description: "AI Assistant Agent",
              output_key: typeof data.name === "string" ? data.name : label,
              suggested_questions: "false",
              reasoning_effort: "Low",
              max_output_tokens: "4096",
              ...stringFieldValues(details),
            },
    } as AgentCanvasNodeData;
  }

  if (["function", "tool", "action"].includes(nodeType)) {
    const detailRecord = details && typeof details === "object" && !Array.isArray(details)
      ? details as Record<string, unknown>
      : {};
    return {
      ...data,
      nodeType: "action",
      label,
      name: typeof data.name === "string" ? data.name : label,
      kind: nodeType === "tool" ? "tool" : "function",
      description:
        typeof data.description === "string"
          ? data.description
          : typeof detailRecord.description === "string"
            ? detailRecord.description
            : "",
      source: typeof data.source === "string" ? data.source : "",
      outputKey:
        typeof data.outputKey === "string"
          ? data.outputKey
          : typeof detailRecord.output_key === "string"
            ? detailRecord.output_key
            : label,
      systemPrompt:
        typeof data.systemPrompt === "string"
          ? data.systemPrompt
          : typeof detailRecord.system_prompt === "string"
            ? detailRecord.system_prompt
            : "",
      simulationMode:
        data.simulationMode === "jev_reranker" || detailRecord.simulation_mode === "jev_reranker"
          ? "jev_reranker"
          : data.simulationMode === "llm" || detailRecord.simulation_mode === "llm"
            ? "llm"
            : "function",
    } as ActionCanvasNodeData;
  }

  return data as unknown as CanvasNodeData;
}

function loadCanvasDraft(): { nodes: Node<CanvasNodeData>[]; edges: Edge<CanvasEdgeData>[] } {
  if (typeof window === "undefined") return createInitialCanvas();
  try {
    const saved = JSON.parse(window.localStorage.getItem(RESEARCH_DRAFT_KEY) ?? "null") as {
      version?: number;
      nodes?: Node<CanvasNodeData>[];
      edges?: Edge<CanvasEdgeData>[];
    } | null;
    if (!saved || saved.version !== 1 || !Array.isArray(saved.nodes) || !Array.isArray(saved.edges)) {
      return createInitialCanvas();
    }
    const nodes = saved.nodes.map((savedNode) => {
      const node = {
        ...savedNode,
        ...(savedNode.data.nodeType === "classifier" ? {type: "classifier"} : {}),
        data: normalizeCanvasNodeData(savedNode.data as unknown as Record<string, unknown>),
      } as Node<CanvasNodeData>;
      if (node.data.nodeType !== "decision") return node;
      const current = node.data as DecisionCanvasNodeData & { scenario?: string; questionSet?: string; stateBinding?: string; threshold?: number; builderNotes?: string };
      const productionDecisionName = /^(decision_(intent_router|input_guardrails|tool_response|answer_validation)|jev_policy_action)$/.test(current.name);
      const legacyHardcodedRoutes = !productionDecisionName && !current.isForked && current.routes?.some((route) => route.route === "transaction_query") && current.routes?.some((route) => route.route === "products_info");
      if (legacyHardcodedRoutes) {
        const fallback = createDefaultDecisionConfig(current.name || "decision_1");
        return { ...node, data: { ...fallback, name: current.name || fallback.name, label: current.label || fallback.label } } as Node<CanvasNodeData>;
      }
      if (current.questions && current.stateMappings && current.policyRules) {
        return { ...node, data: { ...current, builderNotes: current.builderNotes ?? "" } } as Node<CanvasNodeData>;
      }
      const fallback = createDefaultDecisionConfig(current.name || "decision_1");
      const templateId = current.scenario === "rag_evidence" ? "rag_evidence" : current.scenario === "tool_response" ? "tool_response" : "intent_routing";
      return { ...node, data: { ...fallback, ...current, templateId, label: current.label || fallback.label } } as Node<CanvasNodeData>;
    });
    return { nodes, edges: saved.edges };
  } catch {
    return createInitialCanvas();
  }
}

function serializableCanvas(nodes: Node<CanvasNodeData>[], edges: Edge<CanvasEdgeData>[]) {
  return {
    version: 1,
    nodes: nodes.map(({ data, ...node }) => ({
      ...node,
      data: Object.fromEntries(Object.entries(data).filter(([key]) => !["onChange", "onDelete", "onSelect", "runtime"].includes(key))),
    })),
    edges,
  };
}

type CanvasSnapshot = {
  nodes: Node<CanvasNodeData>[];
  edges: Edge<CanvasEdgeData>[];
};

type PanelErrorBoundaryProps = {
  children: ReactNode;
  resetKey: string | null;
  onClose: () => void;
};

class PanelErrorBoundary extends Component<
  PanelErrorBoundaryProps,
  { error: Error | null }
> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Node configuration panel failed", error, info.componentStack);
  }

  componentDidUpdate(previous: PanelErrorBoundaryProps) {
    if (previous.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <>
        <button type="button" className="fields-panel__backdrop" onClick={this.props.onClose} />
        <aside className="fields-panel fields-panel--error" role="alertdialog" aria-label="Configuration error">
          <header className="fields-panel__header">
            <div>
              <p className="fields-panel__eyebrow">Configuration unavailable</p>
              <h2>This node could not be opened</h2>
            </div>
            <button type="button" className="fields-panel__close" onClick={this.props.onClose}>×</button>
          </header>
          <div className="fields-panel__body">
            <p>The node data is incomplete or incompatible with this editor. The canvas is still safe.</p>
            <code>{this.state.error.message}</code>
            <button type="button" className="canvas-toolbar__link" onClick={this.props.onClose}>Return to canvas</button>
          </div>
        </aside>
      </>
    );
  }
}

/** Keep history JSON-safe so callback closures and transient runtime state never leak into it. */
function cloneCanvasSnapshot(
  nodes: Node<CanvasNodeData>[],
  edges: Edge<CanvasEdgeData>[],
): CanvasSnapshot {
  const persisted = serializableCanvas(nodes, edges);
  return {
    nodes: JSON.parse(JSON.stringify(persisted.nodes)) as Node<CanvasNodeData>[],
    edges: JSON.parse(JSON.stringify(persisted.edges)) as Edge<CanvasEdgeData>[],
  };
}

function canvasSnapshotSignature(snapshot: CanvasSnapshot): string {
  return JSON.stringify(snapshot);
}

const LAYOUT_COLUMN_GAP = 150;
const LAYOUT_ROW_GAP = 80;
const LAYOUT_PADDING = 80;

function estimatedNodeSize(node: Node<CanvasNodeData>) {
  const measuredWidth = node.measured?.width;
  const measuredHeight = node.measured?.height;
  return {
    width: measuredWidth ?? (node.data.nodeType === "decision" ? 280 : 220),
    height: measuredHeight ?? (node.data.nodeType === "decision" ? 150 : 100),
  };
}

/**
 * Arrange a workflow from left to right using its dependency structure.
 * Cycles are kept together in a final column instead of making layout fail.
 */
function arrangeCanvasNodes(
  nodes: Node<CanvasNodeData>[],
  edges: Edge<CanvasEdgeData>[],
  compact = false,
): Node<CanvasNodeData>[] {
  if (nodes.length < 2) return nodes;

  const nodeIds = new Set(nodes.map((node) => node.id));
  const outgoing = new Map<string, string[]>();
  const incoming = new Map<string, string[]>();
  const indegree = new Map(nodes.map((node) => [node.id, 0]));

  edges.forEach((edge) => {
    if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target) || edge.source === edge.target) return;
    outgoing.set(edge.source, [...(outgoing.get(edge.source) ?? []), edge.target]);
    incoming.set(edge.target, [...(incoming.get(edge.target) ?? []), edge.source]);
    indegree.set(edge.target, (indegree.get(edge.target) ?? 0) + 1);
  });

  const nodeOrder = new Map(nodes.map((node, index) => [node.id, index]));
  const queue = nodes
    .filter((node) => (indegree.get(node.id) ?? 0) === 0)
    .sort((a, b) => {
      if (a.data.nodeType === "start" && b.data.nodeType !== "start") return -1;
      if (b.data.nodeType === "start" && a.data.nodeType !== "start") return 1;
      return (nodeOrder.get(a.id) ?? 0) - (nodeOrder.get(b.id) ?? 0);
    })
    .map((node) => node.id);
  const ranks = new Map<string, number>(queue.map((id) => [id, 0]));
  const visited = new Set<string>();

  while (queue.length > 0) {
    const nodeId = queue.shift()!;
    visited.add(nodeId);
    const nextRank = (ranks.get(nodeId) ?? 0) + 1;
    (outgoing.get(nodeId) ?? []).forEach((targetId) => {
      ranks.set(targetId, Math.max(ranks.get(targetId) ?? 0, nextRank));
      const remaining = (indegree.get(targetId) ?? 1) - 1;
      indegree.set(targetId, remaining);
      if (remaining === 0) queue.push(targetId);
    });
  }

  let finalRank = Math.max(0, ...ranks.values());
  nodes.forEach((node) => {
    if (visited.has(node.id)) return;
    const predecessorRanks = (incoming.get(node.id) ?? [])
      .map((sourceId) => ranks.get(sourceId))
      .filter((rank): rank is number => rank !== undefined);
    const rank = predecessorRanks.length > 0
      ? Math.max(...predecessorRanks) + 1
      : finalRank + 1;
    ranks.set(node.id, rank);
    finalRank = Math.max(finalRank, rank);
  });

  const columns = new Map<number, Node<CanvasNodeData>[]>();
  nodes.forEach((node) => {
    const rank = ranks.get(node.id) ?? 0;
    columns.set(rank, [...(columns.get(rank) ?? []), node]);
  });

  const orderedColumns = [...columns.entries()].sort(([a], [b]) => a - b);
  const columnMetrics = orderedColumns.map(([rank, columnNodes]) => {
    const sorted = [...columnNodes].sort((a, b) =>
      a.position.y - b.position.y || (nodeOrder.get(a.id) ?? 0) - (nodeOrder.get(b.id) ?? 0),
    );
    const sizes = sorted.map(node => compact ? {
      width: node.measured?.width ?? (node.data.nodeType === "classifier" ? 280 : 200),
      height: node.measured?.height ?? (node.data.nodeType === "classifier" ? 240 : 75),
    } : estimatedNodeSize(node));
    return {
      rank,
      nodes: sorted,
      sizes,
      width: Math.max(...sizes.map((size) => size.width)),
      height: sizes.reduce((total, size) => total + size.height, 0)
        + Math.max(0, sizes.length - 1) * (compact ? 22 : LAYOUT_ROW_GAP),
    };
  });
  const tallestColumn = Math.max(...columnMetrics.map((column) => column.height));
  const positions = new Map<string, { x: number; y: number }>();
  let x = LAYOUT_PADDING;

  columnMetrics.forEach((column) => {
    let y = LAYOUT_PADDING + (tallestColumn - column.height) / 2;
    column.nodes.forEach((node, index) => {
      positions.set(node.id, { x, y });
      y += column.sizes[index].height + (compact ? 22 : LAYOUT_ROW_GAP);
    });
    x += column.width + (compact ? 80 : LAYOUT_COLUMN_GAP);
  });

  return nodes.map((node) => ({
    ...node,
    position: positions.get(node.id) ?? node.position,
  }));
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
    case "decision":
      return createDecisionNode(position, index);
    case "classifier":
      return createClassifierNode(position, index);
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

function isDecisionNode(
  node: Node<CanvasNodeData>,
): node is Node<DecisionCanvasNodeData> {
  return node.data.nodeType === "decision";
}

function isClassifierNode(node: Node<CanvasNodeData>): node is Node<ClassifierCanvasNodeData> {
  return node.data.nodeType === "classifier";
}

function CanvasBuilder() {
  const wrapperRef = useRef<HTMLDivElement>(null);
  const { screenToFlowPosition, getNode, fitView } = useReactFlow();
  const nodesInitialized = useNodesInitialized();
  const [pendingGraphFit, setPendingGraphFit] = useState(false);
  useEffect(() => {
    if (!nodesInitialized || !pendingGraphFit) return;
    const frame = requestAnimationFrame(() => {
      void fitView({padding: 0.12, duration: 300});
      setPendingGraphFit(false);
    });
    return () => cancelAnimationFrame(frame);
  }, [nodesInitialized, pendingGraphFit, fitView]);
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
  const [backendAgent, setBackendAgent] = useState(() => loadCanvasContext().backendAgent);
  const [chatOpen, setChatOpen] = useState(false);
  const [graphLoading, setGraphLoading] = useState(false);
  const [appliedClassifierConfig, setAppliedClassifierConfig] = useState<ClassifierConfig | undefined>(() => loadCanvasContext().appliedClassifierConfig);
  const [innovationConfig, setInnovationConfig] = useState<InnovationConfig | undefined>(() => loadCanvasContext().innovationConfig);
  const [innovationDirty, setInnovationDirty] = useState(false);
  const [problemConfig, setProblemConfig] = useState<ProblemConfig | undefined>(() => loadCanvasContext().problemConfig);
  const [problemDirty, setProblemDirty] = useState(false);
  const [fieldVerificationConfig, setFieldVerificationConfig] = useState<ImageFieldVerificationConfig | undefined>(() => loadCanvasContext().fieldVerificationConfig);
  const [fieldVerificationDirty, setFieldVerificationDirty] = useState(false);
  useEffect(() => {
    if (!isProblemWorkflow(backendAgent) || !wrapperRef.current || !nodesInitialized) return;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {void fitView({padding: 0.12, duration: 0});});
    });
    observer.observe(wrapperRef.current);
    return () => {observer.disconnect(); cancelAnimationFrame(frame);};
  }, [backendAgent, nodesInitialized, fitView]);
  const [browserConfig, setBrowserConfig] = useState<BrowserConfig | undefined>(() => loadCanvasContext().browserConfig);
  const [initialCanvas] = useState(loadCanvasDraft);
  const initialSnapshot = useMemo(
    () => cloneCanvasSnapshot(initialCanvas.nodes, initialCanvas.edges),
    [initialCanvas],
  );
  const handlersAttachedRef = useRef(false);
  const historyRef = useRef<{
    past: CanvasSnapshot[];
    future: CanvasSnapshot[];
    current: CanvasSnapshot;
    signature: string;
    restoring: boolean;
    timer: number | null;
  }>({
    past: [],
    future: [],
    current: initialSnapshot,
    signature: canvasSnapshotSignature(initialSnapshot),
    restoring: false,
    timer: null,
  });
  const [historyVersion, setHistoryVersion] = useState(0);

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<CanvasNodeData>>(
    initialCanvas.nodes,
  );
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge<CanvasEdgeData>>(
    initialCanvas.edges,
  );

  useEffect(() => {
    if (loading) return;
    const timer = window.setTimeout(() => {
      // Persist layout/settings, but keep supplied document values ephemeral.
      const savedFieldConfig = fieldVerificationConfig ? {...fieldVerificationConfig,
        supplied_fields: {invoice_number: null, total_amount: null, currency: null}} : undefined;
      window.localStorage.setItem(RESEARCH_DRAFT_KEY, JSON.stringify({...serializableCanvas(nodes, edges), backendAgent, appliedClassifierConfig, innovationConfig, problemConfig, browserConfig, fieldVerificationConfig: savedFieldConfig}));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [edges, loading, nodes, backendAgent, appliedClassifierConfig, innovationConfig, problemConfig, browserConfig, fieldVerificationConfig]);

  useEffect(() => {
    const snapshot = cloneCanvasSnapshot(nodes, edges);
    const signature = canvasSnapshotSignature(snapshot);
    const history = historyRef.current;
    if (history.restoring) {
      history.current = snapshot;
      history.signature = signature;
      history.restoring = false;
      setHistoryVersion((version) => version + 1);
      return;
    }

    if (signature === history.signature) return;

    if (history.timer !== null) window.clearTimeout(history.timer);
    history.timer = window.setTimeout(() => {
      const latest = cloneCanvasSnapshot(nodes, edges);
      const latestSignature = canvasSnapshotSignature(latest);
      const currentHistory = historyRef.current;
      if (latestSignature === currentHistory.signature) return;
      currentHistory.past = [...currentHistory.past, currentHistory.current].slice(-50);
      currentHistory.future = [];
      currentHistory.current = latest;
      currentHistory.signature = latestSignature;
      currentHistory.timer = null;
      setHistoryVersion((version) => version + 1);
    }, 220);
    return () => {
      if (history.timer !== null) window.clearTimeout(history.timer);
    };
  }, [edges, nodes]);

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

  const syncDecisionEdges = useCallback(
    (nodeId: string, routes: DecisionCanvasNodeData["routes"]) => {
      const validHandles = new Set(routes.map((route) => `route-${route.id}`));
      const routeById = new Map(routes.map((route) => [route.id, route]));
      const routeByName = new Map(routes.map((route) => [route.route, route]));
      setEdges((current) => current
        // Keep legacy/default connections. Backend-loaded graphs can use the
        // default handle when a route label was not available during graph
        // hydration; deleting those edges while a Decision drawer is opened
        // makes the canvas appear to lose connections.
        .filter((edge) => {
          if (edge.source !== nodeId || !edge.sourceHandle) return true;
          if (edge.sourceHandle === "default" || validHandles.has(edge.sourceHandle)) return true;
          return Boolean(routeByName.has(String(edge.label ?? edge.data?.route ?? "")));
        })
        .map((edge) => {
          if (edge.source !== nodeId || !edge.sourceHandle?.startsWith("route-")) return edge;
          const route = routeById.get(edge.sourceHandle.replace("route-", ""));
          if (route) return { ...edge, label: route.route, data: { route: route.route }, style: { stroke: "#ef4444", strokeWidth: 2 } };
          const namedRoute = routeByName.get(String(edge.label ?? edge.data?.route ?? ""));
          return namedRoute
            ? { ...edge, sourceHandle: `route-${namedRoute.id}`, label: namedRoute.route, data: { route: namedRoute.route }, style: { stroke: "#ef4444", strokeWidth: 2 } }
            : edge;
        }));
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
                    "name" | "kind" | "description" | "source" | "outputKey" | "systemPrompt" | "simulationMode" | "label"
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
                            outputKey: patch.outputKey ?? entry.data.outputKey,
                            systemPrompt: patch.systemPrompt ?? entry.data.systemPrompt,
                            simulationMode: patch.simulationMode ?? entry.data.simulationMode,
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

        if (withDelete.data.nodeType === "classifier") {
          return { ...withDelete, type: "classifier", data: { ...withDelete.data,
            onSelect: () => { setSelectedNodeId(node.id); setMenuOpen(false); },
            onChange: (patch: {classifierConfig: ClassifierConfig; routes: ClassifierCanvasNodeData["routes"]; name: string; label: string}) => {
              setNodes(current => current.map(entry => entry.id === node.id && entry.data.nodeType === "classifier"
                ? {...entry, data: {...entry.data, ...patch}} : entry));
              syncDecisionEdges(node.id, patch.routes);
            },
          }};
        }

        if (withDelete.data.nodeType === "decision") {
          return {
            ...withDelete,
            data: {
              ...withDelete.data,
              onSelect: () => {
                setSelectedNodeId(node.id);
                setMenuOpen(false);
              },
              onChange: (patch: Partial<DecisionCanvasNodeData>) => {
                // Do not read `nodes` from this handler's render closure.
                // Backend graph loading installs handlers before React has
                // committed the incoming nodes, so that closure can belong to
                // an older canvas and used to make route handles stale.
                // `syncDecisionEdges` remaps existing edges by route label.
                const effectivePatch = patch;
                setNodes((current) => current.map((entry) =>
                  entry.id === node.id && entry.data.nodeType === "decision"
                    ? { ...entry, data: { ...entry.data, ...effectivePatch, label: effectivePatch.name ?? effectivePatch.label ?? entry.data.label, name: effectivePatch.name ?? entry.data.name, routes: effectivePatch.routes ?? entry.data.routes } }
                    : entry,
                ));
                if (patch.routes) syncDecisionEdges(node.id, patch.routes);
              },
            },
          };
        }

        return withDelete;
      }),
    [deleteNode, setMenuOpen, setNodes, syncDecisionEdges, syncHitlEdges, syncRouterEdges],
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

  const installBackendGraph = useCallback((graph: BackendGraph) => {
      const backendNodes = graph.nodes.map((node) => ({
        ...node,
        type: node.data?.nodeType === "decision" ? "decision" : node.data?.nodeType === "classifier" ? "classifier" : "adkWorkflow",
        data: normalizeCanvasNodeData(node.data),
      })) as unknown as Node<CanvasNodeData>[];
      const backendEdges = graph.edges.map((edge) => {
        const sourceNode = graph.nodes.find((node) => node.id === edge.source);
        const routes = Array.isArray(sourceNode?.data?.routes)
          ? (sourceNode.data.routes as Array<{ id: string; route: string }>)
          : [];
        const route = routes.find((entry) => entry.route === edge.label);
        return {
          ...edge,
          sourceHandle: route
            ? `route-${route.id}`
            : sourceNode?.data?.nodeType === "decision"
              ? "default"
              : undefined,
          type: edge.type ?? "smoothstep",
          data: edge.label ? { route: edge.label } : {},
        };
      }) as Edge<CanvasEdgeData>[];
      handlersAttachedRef.current = true;
      const beginner = isProblemWorkflow(graph.agentName) || ["simple_classifier", "image_intake", "image_field_verification", "simple_router_baseline", "decision_workbench", "native_dataflow_example"].includes(graph.agentName);
      setNodes(attachNodeHandlers(beginner ? arrangeCanvasNodes(backendNodes, backendEdges, true) : backendNodes));
      setEdges(backendEdges);
      const classifier = backendNodes.find(isClassifierNode);
      setAppliedClassifierConfig(["simple_classifier", "image_intake"].includes(graph.agentName) ? classifier?.data.classifierConfig : undefined);
      setInnovationConfig(graph.innovationConfig);
      setProblemConfig(graph.problemConfig);
      setFieldVerificationConfig(graph.fieldVerificationConfig);
      setBrowserConfig(graph.browserConfig);
      setSelectedNodeId(null);
      setPendingGraphFit(true);
  }, [attachNodeHandlers, fitView, setEdges, setNodes]);

  const loadBackendGraph = useCallback(async () => {
    setGraphLoading(true);
    setError(null);
    try {
      installBackendGraph(await fetchAgentGraph(backendAgent));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load ADK2 graph");
    } finally {
      setGraphLoading(false);
    }
  }, [backendAgent, installBackendGraph]);

  const initialProblemLoaded = useRef(false);
  useEffect(() => {
    if (initialProblemLoaded.current || loading) return;
    initialProblemLoaded.current = true;
    if (isProblemWorkflow(backendAgent) && !problemConfig) void loadBackendGraph();
  }, [loading, backendAgent, problemConfig, loadBackendGraph]);

  const applyClassifier = useCallback(async (config: ClassifierConfig) => {
    const graph = await (backendAgent === "image_intake" ? compileImageGraph(config) : compileClassifierGraph(config));
    installBackendGraph(graph);
    setBackendAgent(graph.agentName);
    const id = graph.nodes.find(node => node.data.nodeType === "classifier")?.id;
    if (id) setSelectedNodeId(id);
  }, [installBackendGraph, backendAgent]);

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
      } else {
        const decisionSource = rawSource && (rawSource.data.nodeType === "decision" || rawSource.data.nodeType === "classifier")
          ? (rawSource as Node<DecisionCanvasNodeData | ClassifierCanvasNodeData>)
          : null;
        if (decisionSource && connection.sourceHandle?.startsWith("route-")) {
          const routeId = connection.sourceHandle.replace("route-", "");
          const routeDef = decisionSource.data.routes.find((entry) => entry.id === routeId);
          route = routeDef?.route;
          label = route;
          style = { stroke: "#ef4444", strokeWidth: 2 };
        }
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

  const restoreCanvasSnapshot = useCallback(
    (snapshot: CanvasSnapshot) => {
      const history = historyRef.current;
      if (history.timer !== null) window.clearTimeout(history.timer);
      history.timer = null;
      history.restoring = true;
      setNodes(attachNodeHandlers(snapshot.nodes));
      setEdges(snapshot.edges);
      setSelectedNodeId((selectedId) =>
        selectedId && snapshot.nodes.some((node) => node.id === selectedId)
          ? selectedId
          : null,
      );
    },
    [attachNodeHandlers, setEdges, setNodes],
  );

  const undo = useCallback(() => {
    const history = historyRef.current;
    const previous = history.past.at(-1);
    if (!previous) return;
    history.past = history.past.slice(0, -1);
    history.future = [...history.future, history.current].slice(-50);
    history.current = previous;
    history.signature = canvasSnapshotSignature(previous);
    setHistoryVersion((version) => version + 1);
    restoreCanvasSnapshot(previous);
  }, [restoreCanvasSnapshot]);

  const redo = useCallback(() => {
    const history = historyRef.current;
    const next = history.future.at(-1);
    if (!next) return;
    history.future = history.future.slice(0, -1);
    history.past = [...history.past, history.current].slice(-50);
    history.current = next;
    history.signature = canvasSnapshotSignature(next);
    setHistoryVersion((version) => version + 1);
    restoreCanvasSnapshot(next);
  }, [restoreCanvasSnapshot]);

  useEffect(() => {
    const handleHistoryShortcut = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey)) return;
      const key = event.key.toLowerCase();
      if (key === "z") {
        event.preventDefault();
        if (event.shiftKey) redo();
        else undo();
      } else if (key === "y") {
        event.preventDefault();
        redo();
      }
    };
    window.addEventListener("keydown", handleHistoryShortcut);
    return () => window.removeEventListener("keydown", handleHistoryShortcut);
  }, [redo, undo]);

  const selectConfigurableNode: NodeMouseHandler<Node<CanvasNodeData>> = useCallback(
    (event, node) => {
      event.stopPropagation();
      if (
        node.data.nodeType === "agent" ||
        node.data.nodeType === "action" ||
        node.data.nodeType === "state_set" ||
        node.data.nodeType === "router" ||
        node.data.nodeType === "while" ||
        node.data.nodeType === "hitl"
        || node.data.nodeType === "decision"
        || node.data.nodeType === "classifier"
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
  const selectedDecisionNode =
    selectedNode && isDecisionNode(selectedNode) ? selectedNode : null;
  const selectedClassifierNode = selectedNode && isClassifierNode(selectedNode) ? selectedNode : null;

  const decisionAvailableOutputs = useMemo<DecisionOutputSource[]>(() => {
    const target = selectedDecisionNode ?? selectedClassifierNode;
    if (!target) return [];
    const upstreamIds = new Set<string>();
    const pending = edges
      .filter((edge) => edge.target === target.id)
      .map((edge) => edge.source);
    while (pending.length) {
      const id = pending.pop()!;
      if (upstreamIds.has(id)) continue;
      upstreamIds.add(id);
      edges.filter((edge) => edge.target === id).forEach((edge) => pending.push(edge.source));
    }
    return nodes.flatMap((entry): DecisionOutputSource[] => {
      if (!upstreamIds.has(entry.id)) return [];
      if (entry.data.nodeType === "agent") {
        const outputKey = String(entry.data.fieldValues?.output_key || entry.data.name).trim();
        return outputKey ? [{
          nodeId: entry.id,
          nodeName: entry.data.name,
          nodeType: "agent",
          outputKey,
          fieldPaths: ["answer", "evidence_used", "recommended_action"],
        }] : [];
      }
      if (entry.data.nodeType === "action") {
        const outputKey = String(entry.data.outputKey || entry.data.name).trim();
        const fieldPaths = outputKey === "validated_search_bank_policy"
          ? ["documents", "raw_result", "query", "status"]
          : outputKey === "validated_extract_document_fields"
            ? ["source_text", "invoice_id", "supplier", "subtotal", "tax", "total_payable", "currency", "due_date", "parse_errors", "status"]
            : ["status", "message", "data"];
        return outputKey ? [{ nodeId: entry.id, nodeName: entry.data.name, nodeType: "action", outputKey, fieldPaths }] : [];
      }
      return [];
    });
  }, [edges, nodes, selectedDecisionNode, selectedClassifierNode]);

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
        Pick<ActionCanvasNodeData, "name" | "kind" | "description" | "source" | "outputKey" | "systemPrompt" | "simulationMode" | "label">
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

  const autoArrangeCanvas = useCallback(() => {
    if (nodes.length < 2) return;
    setSelectedNodeId(null);
    setMenuOpen(false);
    setNodes((current) => arrangeCanvasNodes(current, edges));
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => void fitView({ padding: 0.18, duration: 500 }));
    });
  }, [edges, fitView, nodes.length, setNodes]);

  const clearCanvas = useCallback(() => {
    if (nodes.length === 0 && edges.length === 0) return;
    const confirmed = window.confirm(
      "Clear every node and connection from this canvas? You can undo this action.",
    );
    if (!confirmed) return;
    setSelectedNodeId(null);
    setMenuOpen(false);
    setNodes([]);
    setEdges([]);
  }, [edges.length, nodes.length, setEdges, setNodes]);

  const statusText = useMemo(() => {
    if (loading) return "Loading model fields…";
    if (error) return error;
    return `${nodes.length} node${nodes.length === 1 ? "" : "s"} · ${edges.length} edge${edges.length === 1 ? "" : "s"}`;
  }, [edges.length, error, loading, nodes.length]);

  const canUndo = historyRef.current.past.length > 0;
  const canRedo = historyRef.current.future.length > 0;

  return (
    <div className="canvas-shell">
      <header className="canvas-toolbar">
        <div className="canvas-toolbar__identity">
          <h1>Workflow canvas</h1>
          <p>Explore Atenxion-style workflows with native ADK 2.14 primitives. Most decisions route through ClassifierNode; Score uses classify() in a FunctionNode.</p>
        </div>

        <div className="canvas-toolbar__workspace">
          <div className="canvas-toolbar__group canvas-toolbar__group--run">
            <span className="canvas-toolbar__group-label">Run workflow</span>
            <label className="canvas-toolbar__graph-select">
              <span>Backend graph</span>
              <select value={backendAgent} onChange={(event) => setBackendAgent(event.target.value)}>
                <optgroup label="Evidence and readiness gates">
                  <option value="problem_opinionated">1 · Opinionated agent workflows</option>
                  <option value="problem_uncertainty">5 · Clarify before choosing</option>
                  <option value="problem_evidence">6 · Answer only with enough evidence</option>
                </optgroup>
                <optgroup label="Eligibility and intake gates">
                  <option value="problem_efficiency">2 · Avoid unnecessary generation</option>
                  <option value="image_intake">3 · Is this invoice image usable?</option>
                </optgroup>
                <optgroup label="Verifiers">
                  <option value="browser_decision_benchmark">4 · Browser research · Verify completion</option>
                  <option value="browser_standup_draft">4a · Atenxion standup · review before save</option>
                  <option value="problem_verification">7 · Verify completion claims</option>
                  <option value="image_field_verification">10 · Verify extracted image fields</option>
                </optgroup>
                <optgroup label="Workflow Audit">
                  <option value="problem_regression">8 · Find behavior regressions</option>
                </optgroup>
                <optgroup label="Decision Routing">
                  <option value="simple_router_baseline">Intent routing · Agent baseline</option>
                  <option value="simple_classifier">Intent routing · ClassifierNode</option>
                  <option value="problem_customer_tone_score">9 · Adapt support tone with Score</option>
                  <option value="problem_capability_dispatch">11 · Choose a safe capability + typed arguments</option>
                </optgroup>
              </select>
            </label>
            <button type="button" className="canvas-toolbar__load" onClick={() => void loadBackendGraph()} disabled={graphLoading}>
              {graphLoading ? "Loading…" : "Load graph"}
            </button>
            <button
              type="button"
              className="canvas-toolbar__test-agent"
              disabled={graphLoading || (backendAgent === "image_field_verification" ? (!fieldVerificationConfig || fieldVerificationDirty) : isProblemWorkflow(backendAgent) ? (!problemConfig || `problem_${problemConfig.pattern}` !== backendAgent || problemDirty) : backendAgent === "decision_workbench" ? (!innovationConfig || innovationDirty) : ["simple_classifier", "image_intake"].includes(backendAgent) && (!appliedClassifierConfig || !nodes.some(node => isClassifierNode(node) && JSON.stringify(node.data.classifierConfig) === JSON.stringify(appliedClassifierConfig))))}
              onClick={() => setChatOpen(true)}
              title="Run the selected backend agent chain"
            >
              Test Agent
            </button>
          </div>

          <div className="canvas-toolbar__group canvas-toolbar__group--canvas">
            <span className="canvas-toolbar__group-label">Canvas</span>
            <button
              type="button"
              className="canvas-toolbar__link"
              onClick={autoArrangeCanvas}
              disabled={nodes.length < 2}
              title="Organize nodes by workflow dependency"
            >
              ✨ Arrange
            </button>
            <div className="canvas-history" aria-label="Canvas history">
              <button
                type="button"
                className="canvas-history__button"
                onClick={undo}
                disabled={!canUndo}
                title="Undo (Ctrl/Cmd+Z)"
                aria-label="Undo"
              >
                ↶
              </button>
              <button
                type="button"
                className="canvas-history__button"
                onClick={redo}
                disabled={!canRedo}
                title="Redo (Ctrl/Cmd+Shift+Z)"
                aria-label="Redo"
              >
                ↷
              </button>
              <span className="canvas-history__status" aria-live="polite">
                {historyVersion > 0 ? `${historyRef.current.past.length} undo` : "History ready"}
              </span>
            </div>
            <button type="button" className="canvas-toolbar__link" onClick={addLoopExample}>
              ↻ Loop example
            </button>
            <a className="canvas-toolbar__resume" href="/explorer/resume.html">
              Resume demo
            </a>
            <button
              type="button"
              className="canvas-toolbar__clear"
              onClick={clearCanvas}
              disabled={nodes.length === 0 && edges.length === 0}
              title="Remove every node and connection"
            >
              Clear
            </button>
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
        </div>
      </header>

      {backendAgent === "image_field_verification" ? <ImageFieldVerificationControls applied={fieldVerificationConfig} onApply={installBackendGraph} onDirtyChange={setFieldVerificationDirty}/>
        : backendAgent === "browser_decision_benchmark" ? <section className="showcase-overview"><h3>Browser research · Verify completion</h3><p>Agent plans one action → FunctionNode executes and observes → selected verifier checks the answer → native ADK edges finish or retry.</p><p>Open Test Agent to choose a verifier, watch actual browser evidence, or compare accuracy, latency and estimated cost. Public read-only websites only. Production Atenxion is unchanged.</p></section> : backendAgent === "browser_standup_draft" ? <section className="showcase-overview"><h3>Atenxion standup · draft, verify, review</h3><p>Authenticate in an isolated browser → the GPT-6 Luna Agent stages only the update you provide → a selected ADK ClassifierNode checks it → you review and explicitly confirm any save.</p><p>Uses real company-board data. Draft and page content are sent to the selected model provider only after opt-in; temporary run state is memory-only and expires. Save is a separate, explicit action.</p></section> : isProblemWorkflow(backendAgent) ? <ProblemWorkflowControls key={backendAgent} agentName={backendAgent} applied={problemConfig} onApply={installBackendGraph} onDirtyChange={setProblemDirty}/> : backendAgent === "decision_workbench" ? <InnovationControls applied={innovationConfig} onApply={installBackendGraph} onDirtyChange={setInnovationDirty}/> : <ShowcaseOverview agentName={backendAgent}/>}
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
            onNodeClick={selectConfigurableNode}
            onEdgeMouseEnter={onEdgeMouseEnter}
            onEdgeMouseLeave={onEdgeMouseLeave}
            onNodeDoubleClick={selectConfigurableNode}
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
            {!isProblemWorkflow(backendAgent) && !["simple_classifier", "image_intake", "image_field_verification", "simple_router_baseline", "decision_workbench", "native_dataflow_example"].includes(backendAgent) && <MiniMap
              nodeColor={(node) => {
                if (node.type === "action") return "#f97316";
                if (node.type === "router") return "#a855f7";
                if (node.type === "while") return "#06b6d4";
                if (node.type === "hitl") return "#14b8a6";
                if (node.type === "classifier") return "#0f766e";
                if (node.type === "decision") return "#ef4444";
                if (node.type === "state_set") return "#f59e0b";
                if (node.type === "start") return "#22c55e";
                if (node.type === "end") return "#f43f5e";
                return "#6366f1";
              }}
              maskColor="rgba(241, 245, 249, 0.72)"
            />}
            <Controls showInteractive={false} />
          </ReactFlow>

          <PanelErrorBoundary
            resetKey={selectedNodeId}
            onClose={() => setSelectedNodeId(null)}
          >
            {selectedAgentNode && agentFields ? (
              <AgentFieldsPanel
                nodeName={selectedAgentNode.data.name ?? selectedAgentNode.data.label}
                fields={agentFields}
                values={selectedAgentNode.data.fieldValues ?? {}}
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
            {selectedDecisionNode ? (
              <DecisionFieldsPanel
                node={selectedDecisionNode.data}
                availableOutputs={decisionAvailableOutputs}
                onChange={(patch) => selectedDecisionNode.data.onChange?.(patch)}
                onClose={() => setSelectedNodeId(null)}
              />
            ) : null}
            {selectedClassifierNode && <ClassifierFieldsPanel key={selectedClassifierNode.id}
              node={selectedClassifierNode.data} availableOutputs={decisionAvailableOutputs}
              onClose={() => setSelectedNodeId(null)} onApply={applyClassifier}
              canApply={["simple_classifier", "image_intake"].includes(backendAgent)}
              imageWorkflow={backendAgent === "image_intake"}
              workflowNotice={backendAgent === "browser_decision_benchmark" ? "Inspection only. Configure and run the full benchmark in Test Agent." : isProblemWorkflow(backendAgent) ? "Node test only. Configure this workflow with its controls above." : backendAgent === "decision_workbench" ? "Node test only. Configure the full workflow with its controls above." : undefined}
              isApplied={JSON.stringify(selectedClassifierNode.data.classifierConfig) === JSON.stringify(appliedClassifierConfig)} />}
          </PanelErrorBoundary>
      </div>
      {backendAgent === "browser_decision_benchmark" ? chatOpen && <BrowserBenchmarkPanel config={browserConfig}
        onGraph={installBackendGraph} onClose={() => setChatOpen(false)}
        onActive={name => setNodes(current => current.map(node => ({...node, style: {...node.style,
          boxShadow: name && (("name" in node.data && node.data.name === name) || node.id.endsWith(`:${name}`)) ? "0 0 0 4px #14b8a677" : undefined}})))}/>
        : backendAgent === "browser_standup_draft" ? chatOpen && <StandupDraftPanel onGraph={installBackendGraph} onClose={() => setChatOpen(false)} />
        : <AgentChatDrawer
        open={chatOpen}
        agentName={backendAgent}
        classifierConfig={["simple_classifier", "image_intake"].includes(backendAgent) ? appliedClassifierConfig : undefined}
        innovationConfig={backendAgent === "decision_workbench" ? innovationConfig : undefined}
        problemConfig={isProblemWorkflow(backendAgent) ? problemConfig : undefined}
        fieldVerificationConfig={backendAgent === "image_field_verification" ? fieldVerificationConfig : undefined}
        onClose={() => setChatOpen(false)}
      />}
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
