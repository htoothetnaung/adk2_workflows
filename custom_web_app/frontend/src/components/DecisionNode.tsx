import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { DecisionCanvasNodeData } from "../types";
import { NodeShell } from "./NodeShell";

export function DecisionNode({ data }: NodeProps & { data: DecisionCanvasNodeData }) {
  return (
    <NodeShell onDelete={data.onDelete}>
      <div
        className="canvas-node canvas-node--decision"
        onClick={(event) => {
          // Keep selection reliable even when a nested handle/label prevents
          // React Flow's delegated onNodeClick from firing.
          event.stopPropagation();
          data.onSelect?.();
        }}
        role="button"
        tabIndex={0}
        aria-label={`Configure ${data.name}`}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            data.onSelect?.();
          }
        }}
      >
        <Handle type="target" position={Position.Left} isConnectable />
        <div className="canvas-node__decision-icon" aria-hidden="true">✦</div>
        <div className="canvas-node__label">
          <span className="canvas-node__type">Decision · Jev</span>
          <strong>{data.name}</strong>
          <small>{data.templateId} · {data.questions.filter((question) => question.enabled).length} questions</small>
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
        <Handle id="default" type="source" position={Position.Right} isConnectable />
      </div>
    </NodeShell>
  );
}
