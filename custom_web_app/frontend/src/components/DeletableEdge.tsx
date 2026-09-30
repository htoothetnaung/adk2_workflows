import { type MouseEvent } from "react";
import {
  BaseEdge,
  EdgeLabelRenderer,
  getSmoothStepPath,
  useInternalNode,
  useReactFlow,
  type Edge,
  type EdgeProps,
} from "@xyflow/react";

import type { CanvasEdgeData } from "../types";
import { useEdgeHover } from "./EdgeHoverContext";

type DeletableEdgeType = Edge<CanvasEdgeData, "deletable">;

export function DeletableEdge({
  id,
  source,
  target,
  data,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  label,
  labelStyle,
  style,
  markerEnd,
  markerStart,
  selected,
  pathOptions,
}: EdgeProps<DeletableEdgeType>) {
  const { setEdges } = useReactFlow();
  const sourceNode = useInternalNode(source);
  const targetNode = useInternalNode(target);
  const { hoveredEdgeId, pinEdgeHover, unpinEdgeHover } = useEdgeHover();

  let [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    ...pathOptions,
  });

  if (data?.loop) {
    // Return outside the endpoint cards, including when both handles share a node.
    const top = Math.min(
      sourceNode?.internals.positionAbsolute.y ?? sourceY,
      targetNode?.internals.positionAbsolute.y ?? targetY,
    ) - 80;
    const right = sourceX + 48;
    const left = targetX - 48;
    const radius = 16;
    edgePath = `M ${sourceX} ${sourceY}
      L ${right - radius} ${sourceY} Q ${right} ${sourceY} ${right} ${sourceY - radius}
      L ${right} ${top + radius} Q ${right} ${top} ${right - radius} ${top}
      L ${left + radius} ${top} Q ${left} ${top} ${left} ${top + radius}
      L ${left} ${targetY - radius} Q ${left} ${targetY} ${left + radius} ${targetY}
      L ${targetX} ${targetY}`;
    labelX = (right + left) / 2;
    labelY = top;
  }

  const onDelete = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    setEdges((edges) => edges.filter((edge) => edge.id !== id));
  };

  const showDelete = selected || hoveredEdgeId === id;
  const controlY = label || data?.loop ? labelY - 22 : labelY;

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        labelX={labelX}
        labelY={labelY}
        label={data?.loop ? (label ? `${label} · Repeat` : "Repeat") : label}
        labelStyle={data?.loop ? { ...labelStyle, fill: "#0e7490", fontWeight: 600 } : labelStyle}
        style={data?.loop ? { ...style, stroke: "#0891b2", strokeDasharray: "7 5" } : style}
        markerEnd={markerEnd}
        markerStart={markerStart}
        interactionWidth={24}
      />
      <EdgeLabelRenderer>
        <div
          className={
            showDelete
              ? "canvas-edge__controls canvas-edge__controls--active"
              : "canvas-edge__controls"
          }
          style={{
            transform: `translate(-50%, -50%) translate(${labelX}px,${controlY}px)`,
          }}
          onMouseEnter={() => pinEdgeHover(id)}
          onMouseLeave={() => unpinEdgeHover(id)}
        >
          <button
            type="button"
            className={
              showDelete
                ? "canvas-edge__delete canvas-edge__delete--visible"
                : "canvas-edge__delete"
            }
            aria-label="Delete edge"
            aria-hidden={!showDelete}
            tabIndex={showDelete ? 0 : -1}
            onClick={onDelete}
          >
            ×
          </button>
        </div>
      </EdgeLabelRenderer>
    </>
  );
}
