import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Background,
  Controls,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import {
  fetchResumeInfo,
  stopResumeRun,
  streamResumeRun,
  type ResumeEvent,
  type ResumeNodeState,
  type ResumeRunResponse,
  type ResumeSessionInfo,
} from "../api/client";
import "../App.css";
import "./resumeDemo.css";
import { ResumeWorkflowNode } from "./ResumeNode";

const nodeTypes = {
  adkWorkflow: ResumeWorkflowNode,
};

function newSessionId(): string {
  return `resume-${crypto.randomUUID().replace(/-/g, "").slice(0, 10)}`;
}

function asFlowNodes(graph: ResumeRunResponse["graph"] | undefined): Node[] {
  return (graph?.nodes ?? []).map((node) => ({
    ...node,
    type: "adkWorkflow",
    data: node.data,
  }));
}

function asFlowEdges(graph: ResumeRunResponse["graph"] | undefined): Edge[] {
  return (graph?.edges ?? []).map((edge) => ({
    ...edge,
    type: "smoothstep",
  }));
}

function Elapsed({ active }: { active: boolean }) {
  const started = useRef(Date.now());
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!active) return;
    started.current = Date.now();
    setElapsed(0);
    const id = window.setInterval(() => {
      setElapsed((Date.now() - started.current) / 1000);
    }, 250);
    return () => window.clearInterval(id);
  }, [active]);

  if (!active) return null;
  return <em>{elapsed.toFixed(1)}s elapsed</em>;
}

function EventLog({ events }: { events: ResumeEvent[] }) {
  const endRef = useRef<HTMLLIElement | null>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [events.length]);

  if (!events.length) {
    return <p className="resume-demo__empty">Events will stream here as nodes run.</p>;
  }

  return (
    <ol className="resume-demo__events">
      {events.map((event, index) => (
        <li
          key={event.id || `${event.path}-${index}`}
          className={`resume-demo__event resume-demo__event--${event.runtimeStatus ?? "pending"}`}
          ref={index === events.length - 1 ? endRef : undefined}
        >
          <div>
            <strong>{event.nodeName ?? event.author ?? "workflow"}</strong>
            <span>{event.runtimeStatus ?? (event.output ? "output" : "event")}</span>
          </div>
          <code>
            {event.summary ?? event.message ?? event.path}
            {event.errorCode ? `\n${event.errorCode}: ${event.errorMessage}` : ""}
          </code>
        </li>
      ))}
    </ol>
  );
}

function ResumeDemoCanvas() {
  const reactFlow = useReactFlow();
  const fitted = useRef(false);
  const sessionRef = useRef<string | null>(null);
  const [info, setInfo] = useState<ResumeSessionInfo | null>(null);
  const [payload, setPayload] = useState<ResumeRunResponse | null>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const applyPayload = useCallback(
    (next: ResumeRunResponse) => {
      if (next.sessionId) sessionRef.current = next.sessionId;
      setPayload(next);
      setNodes(asFlowNodes(next.graph));
      setEdges(asFlowEdges(next.graph));
      if (!fitted.current && next.graph.nodes.length) {
        fitted.current = true;
        window.requestAnimationFrame(() => {
          reactFlow.fitView({ padding: 0.2 });
        });
      }
    },
    [reactFlow, setEdges, setNodes],
  );

  useEffect(() => {
    fetchResumeInfo()
      .then((next) => {
        setInfo(next);
        if (next.graph) {
          setNodes(asFlowNodes(next.graph));
          setEdges(asFlowEdges(next.graph));
          window.requestAnimationFrame(() => {
            reactFlow.fitView({ padding: 0.2 });
            fitted.current = true;
          });
        }
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, [reactFlow, setEdges, setNodes]);

  const runStart = useCallback(async () => {
    const sessionId = newSessionId();
    sessionRef.current = sessionId;
    setRunning(true);
    setError(null);
    try {
      await streamResumeRun(
        "/resume/stream/start",
        { session_id: sessionId, message: "ORD-1" },
        applyPayload,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  }, [applyPayload]);

  const runStop = useCallback(async () => {
    const sessionId = sessionRef.current ?? payload?.sessionId;
    if (!sessionId) return;
    setError(null);
    try {
      await stopResumeRun(sessionId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [payload]);

  const runResume = useCallback(async () => {
    if (!payload?.sessionId || !payload.invocationId) return;
    sessionRef.current = payload.sessionId;
    setRunning(true);
    setError(null);
    try {
      await streamResumeRun(
        "/resume/stream/resume",
        {
          session_id: payload.sessionId,
          invocation_id: payload.invocationId,
        },
        applyPayload,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  }, [applyPayload, payload]);

  const nodeStates: ResumeNodeState[] = useMemo(() => {
    if (payload?.nodes?.length) return payload.nodes;
    return (info?.nodes ?? info?.pipelineNodes ?? []).map((item) =>
      typeof item === "string"
        ? {
            name: item,
            status: "pending" as const,
            liveCount: 0,
            liveDelta: 0,
            rerunOnResume: true,
            color: "#94a3b8",
            detail: "",
          }
        : item,
    );
  }, [info, payload]);

  const canStop = running && Boolean(sessionRef.current || payload?.sessionId);
  const canResume = Boolean(
    (payload?.interrupted || payload?.failed || payload?.phase === "failed") &&
      payload.sessionId &&
      payload.invocationId &&
      !running,
  );

  return (
    <div className="resume-demo">
      <header className="resume-demo__header">
        <div>
          <h1>ADK 2.0 resume</h1>
          <p>
            Start the pipeline and watch each node on the canvas. <code>process</code>{" "}
            raises a simulated payment-gateway error after a short pause. Hit{" "}
            <strong>Resume</strong> on the same SQLite invocation: completed nodes
            are skipped and the failed node is retried.
          </p>
        </div>
        <div className="resume-demo__actions">
          <button type="button" onClick={runStart} disabled={running}>
            {running && !payload?.isResume ? "Running…" : "Start"}
          </button>
          <button
            type="button"
            className="resume-demo__stop"
            onClick={runStop}
            disabled={!canStop}
          >
            Stop
          </button>
          <button
            type="button"
            className="resume-demo__resume"
            onClick={runResume}
            disabled={!canResume}
          >
            {running && payload?.isResume ? "Resuming…" : "Resume"}
          </button>
        </div>
      </header>

      <section className="resume-demo__meta">
        <div>
          <span>Session service</span>
          <strong>{info?.service ?? "SqliteSessionService"}</strong>
          <code>{info?.dbPath ?? "…"}</code>
        </div>
        <div>
          <span>Session</span>
          <strong>{payload?.sessionId ?? "—"}</strong>
          <code>invocation {payload?.invocationId ?? "—"}</code>
        </div>
        <div>
          <span>Phase</span>
          <strong>{payload?.phase ?? "idle"}</strong>
          <code>
            {payload?.runningNode ? `running ${payload.runningNode}` : `skipped [${payload?.skippedNodes.join(", ") || "none"}]`}
            {" · "}
            resume {payload?.resumeNode ?? payload?.failedNode ?? payload?.interruptedNode ?? "—"}
          </code>
        </div>
      </section>

      {error ? <p className="resume-demo__error">{error}</p> : null}

      <div className="resume-demo__body">
        <div className="resume-demo__canvas">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            nodeTypes={nodeTypes}
            minZoom={0.4}
            colorMode="light"
            nodesDraggable={false}
            nodesConnectable={false}
            proOptions={{ hideAttribution: true }}
          >
            <Background gap={20} color="#cbd5e1" />
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>

        <aside className="resume-demo__side">
          <h2>Processes</h2>
          <p>
            Live Python executions. Fast-forwarded nodes keep the same count; the
            failed <code>process</code> node increments when Resume retries it.
          </p>
          <ul>
            {nodeStates.map((node) => (
              <li key={node.name} className={`resume-demo__node resume-demo__node--${node.status}`}>
                <div>
                  <strong>{node.name}</strong>
                  <span>{node.status}</span>
                </div>
                <code>
                  live={node.liveCount}
                  {typeof node.sleepSeconds === "number" ? ` · sleep ${node.sleepSeconds}s` : ""}
                </code>
                <Elapsed active={node.status === "running" || (node.status === "resume" && running)} />
                {node.lastMessage ? <p>{node.lastMessage}</p> : node.detail ? <p>{node.detail}</p> : null}
              </li>
            ))}
          </ul>

          <h2>Events</h2>
          <EventLog events={payload?.events ?? []} />
        </aside>
      </div>
    </div>
  );
}

export function ResumeDemoApp() {
  return (
    <ReactFlowProvider>
      <ResumeDemoCanvas />
    </ReactFlowProvider>
  );
}
