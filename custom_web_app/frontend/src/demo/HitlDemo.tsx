import { useCallback, useMemo } from "react";
import {
  Background,
  Controls,
  ReactFlow,
  ReactFlowProvider,
  useNodesState,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { HitlNode } from "../components/hitl/HitlNode";
import { createHitlDemoNodes } from "./hitlDemoData";
import "../App.css";
import "./hitlDemo.css";

const demoNodeTypes = {
  hitl: HitlNode,
};

function HitlDemoCanvas() {
  const initialNodes = createHitlDemoNodes();
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);

  const makeSubmitHandler = useCallback(
    (nodeId: string) => (interruptId: string, payload: unknown) => {
      console.log("HITL response submitted", { nodeId, interruptId, payload });
      setNodes((current) =>
        current.map((entry) =>
          entry.id === nodeId
            ? {
                ...entry,
                data: {
                  ...entry.data,
                  runtime: {
                    status: "resolved",
                    request: entry.data.runtime?.request,
                    response: payload,
                  },
                },
              }
            : entry,
        ),
      );
    },
    [setNodes],
  );

  const wiredNodes = useMemo(
    () =>
      nodes.map((node) => ({
        ...node,
        data: {
          ...node.data,
          onSubmitResponse: makeSubmitHandler(node.id),
        },
      })),
    [makeSubmitHandler, nodes],
  );

  return (
    <div className="hitl-demo">
      <header className="hitl-demo__header">
        <div>
          <h1>HITL node demo</h1>
          <p>
            Mock React Flow canvas for the ADK <code>RequestInput</code> gate — basic free text,
            dashboard approval, and rerun routing samples.
          </p>
        </div>
      </header>
      <div className="hitl-demo__canvas">
        <ReactFlow
          nodes={wiredNodes}
          edges={[]}
          onNodesChange={onNodesChange}
          nodeTypes={demoNodeTypes}
          fitView
          minZoom={0.4}
          colorMode="light"
          proOptions={{ hideAttribution: true }}
        >
          <Background gap={20} color="#cbd5e1" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </div>
  );
}

export function HitlDemoApp() {
  return (
    <ReactFlowProvider>
      <HitlDemoCanvas />
    </ReactFlowProvider>
  );
}
