import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { WhileCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

const WHILE_PORTS = [
  { id: "body", label: "body" },
  { id: "exit", label: "exit" },
] as const;

export function WhileNode({ data }: NodeProps & { data: WhileCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--while">
        <Handle type="target" position={Position.Left} isConnectable />

        <div className="canvas-node__icon canvas-node__icon--while" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path
              d="M4.5 12a7.5 7.5 0 0 1 12.4-5.7M19.5 12a7.5 7.5 0 0 1-12.4 5.7"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
            <path
              d="M16.2 4.8 17 8.2l-3.4-.8M7.8 19.2 7 15.8l3.4.8"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </div>

        <div className="canvas-node__label">
          <span className="canvas-node__type">While</span>
          <strong>{data.name}</strong>
          <small className="canvas-node__meta">
            {data.condition.trim() || "no condition"} · max {data.maxIterations}
          </small>
        </div>

        <div className="canvas-node__routes">
          {WHILE_PORTS.map((port, index) => {
            const top = `${((index + 1) / (WHILE_PORTS.length + 1)) * 100}%`;
            return (
              <div key={port.id} className="canvas-node__route-row" style={{ top }}>
                <span className="canvas-node__while-label">{port.label}</span>
                <Handle
                  id={port.id}
                  type="source"
                  position={Position.Right}
                  isConnectable
                  className="canvas-node__while-handle"
                />
              </div>
            );
          })}
        </div>
      </div>
    </NodeShell>
  );
}
