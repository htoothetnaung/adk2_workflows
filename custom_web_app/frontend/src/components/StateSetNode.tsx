import { Handle, Position, type NodeProps } from "@xyflow/react";

import type { StateSetCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

function summarizeEntryCount(entries: StateSetCanvasNodeData["entries"]): string {
  const count = entries.filter((entry) => entry.key.trim()).length;
  return `${count} key${count === 1 ? "" : "s"}`;
}

export function StateSetNode({ data }: NodeProps & { data: StateSetCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--compact canvas-node--state-set">
        <Handle type="target" position={Position.Left} isConnectable />
        <Handle type="source" position={Position.Right} isConnectable />

        <div className="canvas-node__icon canvas-node__icon--state-set" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <rect x="4" y="5" width="16" height="14" rx="3" stroke="currentColor" strokeWidth="1.5" />
            <path d="M8 10h8M8 14h5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        </div>
        <div className="canvas-node__label">
          <span className="canvas-node__type">State Set</span>
          <strong>{data.name}</strong>
          <small className="canvas-node__meta">{summarizeEntryCount(data.entries)}</small>
        </div>
      </div>
    </NodeShell>
  );
}
