import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { RouterCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

export function RouterNode({ data }: NodeProps & { data: RouterCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div className="canvas-node canvas-node--router">
        <Handle type="target" position={Position.Left} isConnectable />

        <div className="canvas-node__router-shape" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path
              d="M12 3 21 12 12 21 3 12Z"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
          </svg>
        </div>

        <div className="canvas-node__label">
          <span className="canvas-node__type">Router</span>
          <strong>{data.name}</strong>
        </div>

        <div className="canvas-node__routes">
          {data.routes.map((route, index) => {
            const top = `${((index + 1) / (data.routes.length + 1)) * 100}%`;
            return (
              <div key={route.id} className="canvas-node__route-row" style={{ top }}>
                <span className="canvas-node__route-label">{route.route}</span>
                <Handle
                  id={`route-${route.id}`}
                  type="source"
                  position={Position.Right}
                  isConnectable
                  className="canvas-node__route-handle"
                />
              </div>
            );
          })}
        </div>
      </div>
    </NodeShell>
  );
}
