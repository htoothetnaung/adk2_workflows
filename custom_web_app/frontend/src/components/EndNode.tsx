import { Handle, Position, type NodeProps } from "@xyflow/react";

import type { EndCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

export function EndNode({ data }: NodeProps & { data: EndCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--compact canvas-node--end">
        <Handle type="target" position={Position.Left} isConnectable />

        <div className="canvas-node__icon canvas-node__icon--end" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.5" />
            <rect x="9" y="9" width="6" height="6" rx="1" fill="currentColor" />
          </svg>
        </div>
        <div className="canvas-node__label">
          <span className="canvas-node__type">End</span>
          <strong>{data.label}</strong>
        </div>
      </div>
    </NodeShell>
  );
}
