import { Handle, Position, type NodeProps } from "@xyflow/react";
import { NodeShell } from "./NodeShell";
import type { ClassifierCallInfo } from "../types";

type AdkWorkflowData = {
  displayLabel?: string;
  label?: string;
  nodeType?: string;
  color?: string;
  details?: Record<string, unknown>;
  classifierCall?: ClassifierCallInfo;
  scenario?: string;
  questionSet?: string;
  stateBinding?: string;
  threshold?: number;
  routes?: Array<{ id: string; route: string; label: string }>;
  onDelete?: () => void;
};

export function AdkWorkflowNode({ data }: NodeProps & { data: AdkWorkflowData }) {
  const color = data.color ?? "#64748b";
  const canDelete = ["agent", "function", "tool", "action", "while", "router", "hitl"].includes(data.nodeType ?? "");
  const rawKind = typeof data.details?.type === "string" ? data.details.type : data.nodeType;
  const nodeKind = data.classifierCall ? "FunctionNode · classify()" : rawKind === "function" || rawKind === "action" ? "FunctionNode" : rawKind ?? "node";
  return (
    <NodeShell onDelete={canDelete ? data.onDelete : undefined}>
      <div className="adk-workflow-node" style={{ borderColor: color }}>
        <Handle type="target" position={Position.Left} />
        <div className="adk-workflow-node__stripe" style={{ background: color }} />
        <div className="adk-workflow-node__body">
          <span className={`adk-workflow-node__type${data.classifierCall ? " adk-workflow-node__type--classifier-call" : ""}`} title={data.classifierCall?.method}>{nodeKind}</span>
          <strong title={data.label}>{data.displayLabel ?? data.label ?? "ADK node"}</strong>
        </div>
        <Handle type="source" position={Position.Right} />
      </div>
    </NodeShell>
  );
}
