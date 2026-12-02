import { AgentNode } from "./AgentNode";
import { ActionNode } from "./ActionNode";
import { AdkWorkflowNode } from "./AdkWorkflowNode";
import { EndNode } from "./EndNode";
import { HitlNode } from "./hitl/HitlNode";
import { RouterNode } from "./RouterNode";
import { StartNode } from "./StartNode";
import { StateSetNode } from "./StateSetNode";
import { WhileNode } from "./WhileNode";
import { DecisionNode } from "./DecisionNode";
import { ClassifierNode } from "./ClassifierNode";

export const nodeTypes = {
  start: StartNode,
  end: EndNode,
  state_set: StateSetNode,
  agent: AgentNode,
  action: ActionNode,
  adkWorkflow: AdkWorkflowNode,
  router: RouterNode,
  while: WhileNode,
  decision: DecisionNode,
  classifier: ClassifierNode,
  hitl: HitlNode,
};
