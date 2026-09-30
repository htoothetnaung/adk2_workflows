import { Handle, Position, type NodeProps } from "@xyflow/react";

export type ResumeCanvasNodeData = {
  label: string;
  nodeType?: string;
  runtimeStatus?: string;
  liveCount?: number;
  liveDelta?: number;
  runtimeDetail?: string;
  lastMessage?: string | null;
  sleepSeconds?: number;
  color?: string;
};

const STATUS_LABELS: Record<string, string> = {
  skipped: "skipped",
  completed: "completed",
  resume: "resume here",
  interrupted: "stopped",
  failed: "failed",
  running: "running",
  pending: "pending",
  waiting: "waiting",
};

export function ResumeWorkflowNode({
  data,
}: NodeProps & { data: ResumeCanvasNodeData }) {
  const status = data.runtimeStatus ?? "pending";
  return (
    <div className={`resume-wf-node resume-wf-node--${status}`}>
      <Handle type="target" position={Position.Left} />
      <Handle type="source" position={Position.Right} />
      <span className="resume-wf-node__status">{STATUS_LABELS[status] ?? status}</span>
      <strong>{data.label}</strong>
      {typeof data.liveCount === "number" ? (
        <span className="resume-wf-node__count">live runs: {data.liveCount}</span>
      ) : null}
      {typeof data.sleepSeconds === "number" && data.nodeType !== "start" ? (
        <span className="resume-wf-node__count">sleep {data.sleepSeconds}s</span>
      ) : null}
      {data.lastMessage ? (
        <span className="resume-wf-node__message">{data.lastMessage}</span>
      ) : null}
    </div>
  );
}
