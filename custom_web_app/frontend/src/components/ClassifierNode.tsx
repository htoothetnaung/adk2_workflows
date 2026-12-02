import { Handle, Position, useUpdateNodeInternals, type NodeProps } from "@xyflow/react";
import { useEffect } from "react";
import type { ClassifierCanvasNodeData } from "../types";
import { CLASSIFIER_ADAPTERS } from "../classifierTypes";
import { NodeShell } from "./NodeShell";
import "./ClassifierFieldsPanel.css";

export function ClassifierNode({ id, data }: NodeProps & { data: ClassifierCanvasNodeData }) {
  const updateInternals = useUpdateNodeInternals();
  const routeSignature = data.routes.map(route => route.id).join("|");
  useEffect(() => { updateInternals(id); }, [id, routeSignature, updateInternals]);
  return <NodeShell onDelete={data.onDelete}>
    <div className="canvas-classifier" role="button" tabIndex={0} aria-label={`Configure classifier ${data.name}`}
      onClick={event => { event.stopPropagation(); data.onSelect?.(); }}
      onKeyDown={event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); data.onSelect?.(); } }}>
      <Handle type="target" position={Position.Left}/>
      <span className="canvas-classifier__kind">{data.classifierConfig.question.type === "score" ? "Score via classify() · " : "Classifier · "}{data.classifierConfig.provider}</span>
      <strong title={data.name}>{data.displayLabel ?? data.name}</strong><small>{CLASSIFIER_ADAPTERS[data.classifierConfig.provider]}</small>
      <small>1 {data.classifierConfig.question.type} question · {data.classifierConfig.answer_key ?? "no state key"}</small>
      <div className="canvas-classifier__routes">{data.routes.map(route => <div key={route.id}>
        <span>{route.label}</span><Handle id={`route-${route.id}`} type="source" position={Position.Right}/>
      </div>)}</div>
    </div>
  </NodeShell>;
}
