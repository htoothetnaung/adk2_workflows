import { type MouseEvent } from "react";
import {
  BaseEdge,
  EdgeLabelRenderer,
  getSmoothStepPath,
  useReactFlow,
  type Edge,
  type EdgeProps,
} from "@xyflow/react";

import type { CanvasEdgeData } from "../types";
import { useEdgeHover } from "./EdgeHoverContext";

type DeletableEdgeType = Edge<CanvasEdgeData, "deletable">;

export function DeletableEdge({
  id,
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
  const { hoveredEdgeId, pinEdgeHover, unpinEdgeHover } = useEdgeHover();

  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    ...pathOptions,
  });

  const onDelete = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    setEdges((edges) => edges.filter((edge) => edge.id !== id));
  };

  const showDelete = selected || hoveredEdgeId === id;
  const controlY = label ? labelY - 22 : labelY;

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        labelX={labelX}
        labelY={labelY}
        label={label}
        labelStyle={labelStyle}
        style={style}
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
