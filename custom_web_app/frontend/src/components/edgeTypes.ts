import type { EdgeTypes } from "@xyflow/react";
import { DeletableEdge } from "./DeletableEdge";

export const edgeTypes = {
  deletable: DeletableEdge,
} satisfies EdgeTypes;
