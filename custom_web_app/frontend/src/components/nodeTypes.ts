import { AgentNode } from "./AgentNode";
import { ActionNode } from "./ActionNode";
import { EndNode } from "./EndNode";
import { HitlNode } from "./hitl/HitlNode";
import { RouterNode } from "./RouterNode";
import { StartNode } from "./StartNode";
import { StateSetNode } from "./StateSetNode";
import { WhileNode } from "./WhileNode";

export const nodeTypes = {
  start: StartNode,
  end: EndNode,
  state_set: StateSetNode,
  agent: AgentNode,
  action: ActionNode,
  router: RouterNode,
  while: WhileNode,
  hitl: HitlNode,
};
