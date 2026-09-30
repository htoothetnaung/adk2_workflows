import { memo, useEffect, useState } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";

import type { HitlNodeData, HitlRoute, HitlRuntimeState } from "../../types/hitl";
import { NodeShell } from "../NodeShell";
import {
  HITL_RESPONSE_TYPE_LABELS,
  createDefaultInternalTarget,
  normalizeHitlRoutes,
  resolveHitlResponseType,
  resolveHitlTargetSystem,
} from "./hitlConfig";
import { formatElapsed, isLargePayload, summarizeResponse } from "./hitlFormatters";
import { HitlResponseForm } from "./HitlResponseForm";
import "./hitl.css";

function resolveStatus(data: HitlNodeData): HitlRuntimeState["status"] {
  return data.runtime?.status ?? "idle";
}

function messagePreview(data: HitlNodeData): string {
  const raw = data.message?.trim() || data.runtime?.request?.message?.trim() || "";
  const firstLine = raw.split("\n").find((line) => line.trim()) ?? "";
  return firstLine;
}

function IdleSummary({ data }: { data: HitlNodeData }) {
  const target = resolveHitlTargetSystem(data);
  const responseType = resolveHitlResponseType(data);
  const responseLabel =
    data.responseSchemaName ?? HITL_RESPONSE_TYPE_LABELS[responseType] ?? "Any";
  const internal = data.internalTarget ?? createDefaultInternalTarget();
  const userLabel = internal.displayName?.trim() || (internal.userRef ? internal.userRef : "Not selected");
  const integrationName = data.externalIntegration?.name?.trim() || "Not configured";

  return (
    <div className="hitl-node__idle">
      <dl className="hitl-node__summary">
        <div>
          <dt>Target</dt>
          <dd>{target === "external" ? "External" : "Internal"}</dd>
        </div>
        {target === "external" ? (
          <div>
            <dt>Integration</dt>
            <dd>{integrationName}</dd>
          </div>
        ) : (
          <div>
            <dt>User</dt>
            <dd>{userLabel}</dd>
          </div>
        )}
        <div>
          <dt>Response</dt>
          <dd>{responseLabel}</dd>
        </div>
      </dl>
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
  data: HitlNodeData;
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
  const external =
    data.channel === "dashboard" || resolveHitlTargetSystem(data) === "external";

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

      {external ? (
        <div className="hitl-node__dashboard-chip">
          Pending in {data.channel === "dashboard" ? "approvals dashboard" : "external system"}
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
  routes: HitlRoute[];
  routeTaken?: string;
}) {
  if (routes.length === 0) {
    return <Handle type="source" position={Position.Right} isConnectable />;
  }

  return (
    <div className="hitl-node__routes">
      {routes.map((route, index) => {
        const top = `${((index + 1) / (routes.length + 1)) * 100}%`;
        const active = routeTaken === route.route;
        return (
          <div key={route.id} className="hitl-node__route-row" style={{ top }}>
            <span
              className={
                active
                  ? "hitl-node__route-label hitl-node__route-label--active"
                  : "hitl-node__route-label"
              }
            >
              {route.route}
            </span>
            <Handle
              id={`route-${route.id}`}
              type="source"
              position={Position.Right}
              isConnectable
              className={
                active
                  ? "hitl-node__route-handle hitl-node__route-handle--active"
                  : "hitl-node__route-handle"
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
}: NodeProps & { data: HitlNodeData }) {
  const status = resolveStatus(data);
  const routeTaken = data.runtime?.routeTaken;
  const routes = normalizeHitlRoutes(data.routes);
  const target = resolveHitlTargetSystem(data);
  const title = messagePreview(data) || data.name?.trim() || data.label;

  return (
    <NodeShell onDelete={data.onDelete}>
      <div
        className={[
          "canvas-node",
          "hitl-node",
          `hitl-node--${status}`,
          target === "external" || data.channel === "dashboard"
            ? "hitl-node--dashboard"
            : "hitl-node--internal",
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
            <span className="canvas-node__type">HITL</span>
            <strong>{title}</strong>
          </div>
        </div>

        {status === "idle" ? <IdleSummary data={data} /> : null}

        {status === "waiting" && data.runtime ? (
          <WaitingBody data={data} runtime={data.runtime} />
        ) : null}

        {status === "resolved" && data.runtime ? (
          <ResolvedBody runtime={data.runtime} />
        ) : null}

        {status === "skipped" ? (
          <div className="hitl-node__skipped">
            <span className="hitl-node__status-tag hitl-node__status-tag--skipped">
              skipped
            </span>
            <p>Conditional gate passed through without pausing.</p>
          </div>
        ) : null}

        <SourceHandles routes={routes} routeTaken={routeTaken} />
      </div>
    </NodeShell>
  );
});
