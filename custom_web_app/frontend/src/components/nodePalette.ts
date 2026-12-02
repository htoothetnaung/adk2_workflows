export type PaletteNodeType =
  | "start"
  | "end"
  | "agent"
  | "action"
  | "router"
  | "while"
  | "decision"
  | "classifier"
  | "hitl";

export const PALETTE_NODES: Array<{
  type: PaletteNodeType;
  label: string;
  description: string;
  iconClass: string;
}> = [
  {
    type: "start",
    label: "Start",
    description: "Workflow entrypoint",
    iconClass: "add-menu__icon--start",
  },
  {
    type: "end",
    label: "End",
    description: "Workflow exit",
    iconClass: "add-menu__icon--end",
  },
  {
    type: "agent",
    label: "Agent",
    description: "LLM agent node",
    iconClass: "add-menu__icon--agent",
  },
  {
    type: "action",
    label: "Action",
    description: "Run a function or tool",
    iconClass: "add-menu__icon--action",
  },
  {
    type: "router",
    label: "Router",
    description: "Route by Event output",
    iconClass: "add-menu__icon--router",
  },
  {
    type: "while",
    label: "While",
    description: "Loop while condition holds",
    iconClass: "add-menu__icon--while",
  },
  {
    type: "decision",
    label: "Decision",
    description: "Jev policy and evaluation gate",
    iconClass: "add-menu__icon--decision",
  },
  {
    type: "classifier",
    label: "Classifier",
    description: "Native ADK node · Jev, Gemini or OpenAI",
    iconClass: "add-menu__icon--decision",
  },
  {
    type: "hitl",
    label: "HITL",
    description: "ADK RequestInput gate",
    iconClass: "add-menu__icon--hitl",
  },
];

export const DRAG_NODE_TYPE_KEY = "application/adk-node-type";
