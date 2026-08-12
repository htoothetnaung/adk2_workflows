import { Handle, Position, type NodeProps } from "@xyflow/react";

import type { StartCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

export function StartNode({ data }: NodeProps & { data: StartCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--compact canvas-node--start">
        <Handle type="source" position={Position.Right} isConnectable />

        <div className="canvas-node__icon canvas-node__icon--start" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.5" />
            <path d="M9.5 12h5M12 9.5v5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        </div>
        <div className="canvas-node__label">
          <span className="canvas-node__type">Start</span>
          <strong>{data.label}</strong>
        </div>
      </div>
    </NodeShell>
  );
}
