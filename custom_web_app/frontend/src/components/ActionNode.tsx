import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { ActionCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

export function ActionNode({ data }: NodeProps & { data: ActionCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--compact canvas-node--action">
        <Handle type="target" position={Position.Left} isConnectable />
        <Handle type="source" position={Position.Right} isConnectable />

        <div className="canvas-node__icon canvas-node__icon--action" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path
              d="M13 3 6 14h5l-1 7 8-12h-5l0-6Z"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
          </svg>
        </div>
        <div className="canvas-node__label">
          <span className={`canvas-node__type${data.classifierCall ? " canvas-node__type--classifier-call" : ""}`} title={data.classifierCall?.method}>
            {data.classifierCall
              ? "FunctionNode · classify()"
              : data.kind === "tool"
                ? "Action · Tool"
                : data.kind === "jev"
                  ? "Action · Jev policy"
                  : "FunctionNode"}
          </span>
          <strong title={data.name}>{data.displayLabel ?? data.name}</strong>
        </div>
      </div>
    </NodeShell>
  );
}
