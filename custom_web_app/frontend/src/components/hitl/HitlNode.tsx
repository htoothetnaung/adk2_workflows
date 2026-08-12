import { memo, useEffect, useState } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";

import type { HitlCanvasNodeData } from "../../types";
import type { HitlRuntimeState } from "../../types/hitl";
import { NodeShell } from "../NodeShell";
import { formatElapsed, isLargePayload, summarizeResponse } from "./hitlFormatters";
import { HitlResponseForm } from "./HitlResponseForm";
import "./hitl.css";

function resolveStatus(data: HitlCanvasNodeData): HitlRuntimeState["status"] {
  return data.runtime?.status ?? "idle";
}

function InterruptIdMeta({ interruptId }: { interruptId: string | "auto" }) {
  const [copied, setCopied] = useState(false);
  const display = interruptId === "auto" ? "auto" : interruptId;

  const onCopy = async () => {
    if (interruptId === "auto") return;
    try {
      await navigator.clipboard.writeText(interruptId);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      setCopied(false);
    }
  };

  return (
    <button
      type="button"
      className="hitl-node__interrupt-id"
      onClick={onCopy}
      disabled={interruptId === "auto"}
      title={interruptId === "auto" ? "Generated at runtime" : "Copy interrupt ID"}
    >
      interruptId: {display}
      {copied ? " · copied" : interruptId === "auto" ? "" : " · copy"}
    </button>
  );
}

function HitlBadges({ data }: { data: HitlCanvasNodeData }) {
  const channelLabel =
    data.channel === "dashboard" && data.assigneeRole
      ? `dashboard · ${data.assigneeRole}`
      : data.channel;

  return (
    <div className="hitl-node__badges">
      <span className="hitl-node__badge hitl-node__badge--channel">{channelLabel}</span>
      {data.conditional ? (
        <span className="hitl-node__badge hitl-node__badge--conditional">may pause</span>
      ) : null}
      {data.rerunOnResume ? (
        <span className="hitl-node__badge hitl-node__badge--rerun">re-entrant</span>
      ) : null}
      <span className="hitl-node__badge hitl-node__badge--schema">
        {data.responseSchemaName ?? "free text"}
      </span>
    </div>
  );
}

function PayloadCard({ payload }: { payload: unknown }) {
  const large = isLargePayload(payload);
  const body = (
    <pre className="hitl-node__payload-json">{JSON.stringify(payload, null, 2)}</pre>
  );

  if (!large) return <div className="hitl-node__payload">{body}</div>;

  return (
    <details className="hitl-node__payload hitl-node__payload--collapsible">
      <summary>Context payload</summary>
      {body}
    </details>
  );
}

function WaitingBody({
  data,
  runtime,
}: {
  data: HitlCanvasNodeData;
  runtime: HitlRuntimeState;
}) {
  const request = runtime.request;
  const [elapsed, setElapsed] = useState(() =>
    runtime.waitingSince ? formatElapsed(runtime.waitingSince) : "waiting",
  );

  useEffect(() => {
    if (!runtime.waitingSince) return;
    const tick = () => setElapsed(formatElapsed(runtime.waitingSince!));
    tick();
    const timer = window.setInterval(tick, 60_000);
    return () => window.clearInterval(timer);
  }, [runtime.waitingSince]);

  const schema = request?.responseSchema ?? data.responseSchema;
  const interruptId = request?.interruptId ?? String(data.interruptId);

  return (
    <div className="hitl-node__waiting">
      {request?.message ? (
        <p className="hitl-node__prompt">{request.message}</p>
      ) : null}

      {request?.payload !== undefined ? <PayloadCard payload={request.payload} /> : null}

      <div className="hitl-node__waiting-meta">
        <span>{elapsed}</span>
        {runtime.attempt && runtime.attempt > 1 ? (
          <span>attempt {runtime.attempt}</span>
        ) : null}
      </div>

      {data.channel === "dashboard" ? (
        <div className="hitl-node__dashboard-chip">
          Pending in approvals dashboard
          {data.assigneeRole ? ` · ${data.assigneeRole}` : ""}
          <span>{elapsed}</span>
        </div>
      ) : (
        <HitlResponseForm
          responseSchema={schema ?? null}
          onSubmit={(payload) => data.onSubmitResponse?.(interruptId, payload)}
        />
      )}
    </div>
  );
}

function ResolvedBody({ runtime }: { runtime: HitlRuntimeState }) {
  const summary = summarizeResponse(runtime.response);

  return (
    <div className="hitl-node__resolved">
      <span className="hitl-node__status-tag hitl-node__status-tag--resolved">resolved</span>
      {summary.expandable ? (
        <details className="hitl-node__response">
          <summary>{summary.compact}</summary>
          <pre>{JSON.stringify(runtime.response, null, 2)}</pre>
        </details>
      ) : (
        <p className="hitl-node__response-line">response: {summary.compact}</p>
      )}
      {runtime.routeTaken ? (
        <p className="hitl-node__route-taken">route: {runtime.routeTaken}</p>
      ) : null}
    </div>
  );
}

function SourceHandles({
  routes,
  routeTaken,
}: {
  routes: string[];
  routeTaken?: string;
}) {
  if (routes.length === 0) {
    return <Handle type="source" position={Position.Right} isConnectable />;
  }

  return (
    <div className="hitl-node__routes">
      {routes.map((route, index) => {
        const top = `${((index + 1) / (routes.length + 1)) * 100}%`;
        const active = routeTaken === route;
        return (
          <div key={route} className="hitl-node__route-row" style={{ top }}>
            <span
              className={
                active
                  ? "hitl-node__route-label hitl-node__route-label--active"
                  : "hitl-node__route-label"
              }
            >
              {route}
            </span>
            <Handle
              id={route}
              type="source"
              position={Position.Right}
              isConnectable
              className={
                active ? "hitl-node__route-handle hitl-node__route-handle--active" : "hitl-node__route-handle"
              }
            />
          </div>
        );
      })}
    </div>
  );
}

export const HitlNode = memo(function HitlNode({
  data,
}: NodeProps & { data: HitlCanvasNodeData }) {
  const status = resolveStatus(data);
  const routeTaken = data.runtime?.routeTaken;

  return (
    <NodeShell onDelete={data.onDelete}>
      <div
        className={[
          "canvas-node",
          "hitl-node",
          `hitl-node--${status}`,
          data.channel === "dashboard" ? "hitl-node--dashboard" : "hitl-node--chat",
        ].join(" ")}
      >
      <Handle type="target" position={Position.Left} isConnectable />

      <div className="hitl-node__header">
        <div className="hitl-node__icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path
              d="M12 3a5 5 0 0 1 5 5v1h1a3 3 0 0 1 0 6h-1v1a5 5 0 0 1-10 0v-1H6a3 3 0 0 1 0-6h1V8a5 5 0 0 1 5-5Z"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinejoin="round"
            />
            <path
              d="M9.5 12h5M12 9.5v5"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
          </svg>
        </div>
        <div className="hitl-node__title-block">
          <span className="canvas-node__type">Human input</span>
          <strong>{data.label}</strong>
        </div>
      </div>

      {status === "idle" ? (
        <div className="hitl-node__idle">
          <HitlBadges data={data} />
          <InterruptIdMeta interruptId={data.interruptId} />
        </div>
      ) : null}

      {status === "waiting" && data.runtime ? (
        <WaitingBody data={data} runtime={data.runtime} />
      ) : null}

      {status === "resolved" && data.runtime ? (
        <ResolvedBody runtime={data.runtime} />
      ) : null}

      {status === "skipped" ? (
        <div className="hitl-node__skipped">
          <span className="hitl-node__status-tag hitl-node__status-tag--skipped">skipped</span>
          <p>Conditional gate passed through without pausing.</p>
        </div>
      ) : null}

      <SourceHandles routes={data.routes} routeTaken={routeTaken} />
      </div>
    </NodeShell>
  );
});
