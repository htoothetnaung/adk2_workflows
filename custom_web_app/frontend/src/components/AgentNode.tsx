import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { AgentCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

export function AgentNode({ data }: NodeProps & { data: AgentCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--compact canvas-node--agent">
        <Handle type="target" position={Position.Left} isConnectable />
        <Handle type="source" position={Position.Right} isConnectable />

        <div className="canvas-node__icon canvas-node__icon--agent" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <rect x="4" y="4" width="16" height="16" rx="4" stroke="currentColor" strokeWidth="1.5" />
            <circle cx="12" cy="10" r="2.5" stroke="currentColor" strokeWidth="1.5" />
            <path d="M8.5 15.5c.9-1.4 2.2-2 3.5-2s2.6.6 3.5 2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        </div>
        <div className="canvas-node__label">
          <span className="canvas-node__type">Agent</span>
          <strong title={data.name}>{data.displayLabel ?? data.name}</strong>
        </div>
      </div>
    </NodeShell>
  );
}
