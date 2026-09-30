import type { HitlNodeData } from "../types/hitl";
import { TIME_OFF_DECISION_SCHEMA } from "./hitlSchemas";

const BASIC_EMAIL_DRAFT = `Please review the following draft email and provide your feedback, approval, or revision notes.

---
Dear Customer,

Thank you for reaching out regarding your recent experience with our service. We sincerely apologize for the inconvenience caused by the delayed shipment and the lack of proactive communication.

We have reviewed your order and confirmed that the package was held at the regional facility due to an address verification issue. Our team has now released the shipment and upgraded delivery at no additional cost.

As a gesture of goodwill, we would like to offer you a 15% discount on your next purchase. Please let us know if this resolution meets your expectations or if you would like us to revise the response before it is sent.

Kind regards,
Customer Support Team
---`;

export function createHitlDemoNodes(): Array<{
  id: string;
  type: "hitl";
  position: { x: number; y: number };
  data: HitlNodeData;
}> {
  return [
    {
      id: "hitl-basic",
      type: "hitl",
      position: { x: 80, y: 80 },
      data: {
        label: "Email review",
        name: "email_review",
        message: BASIC_EMAIL_DRAFT,
        responseType: "text",
        interruptId: "auto",
        interruptMode: "auto",
        responseSchemaName: "Text",
        responseSchema: { type: "string" },
        rerunOnResume: false,
        conditional: false,
        routes: [],
        targetSystem: "internal",
        internalTarget: {
          recipientType: "user",
          userRef: "user_12345",
          displayName: "Jane Smith",
          email: "jane@example.com",
        },
        channel: "chat",
        runtime: {
          status: "waiting",
          request: {
            interruptId: "3f8b2f1a-9c4d-4f2a-b6d1-8e7c9a0b1d2e",
            message: BASIC_EMAIL_DRAFT,
          },
          waitingSince: new Date(Date.now() - 134 * 60_000).toISOString(),
        },
      },
    },
    {
      id: "hitl-advanced",
      type: "hitl",
      position: { x: 520, y: 80 },
      data: {
        label: "Manager approval",
        name: "manager_approval",
        message: "Please review this time off request.",
        interruptId: "manager_approval",
        interruptMode: "custom",
        responseType: "object",
        responseSchemaName: "TimeOffDecision",
        responseSchema: TIME_OFF_DECISION_SCHEMA,
        rerunOnResume: false,
        conditional: true,
        condition: "{{state.requires_review}} == true",
        routes: [],
        targetSystem: "external",
        externalIntegration: {
          name: "Finance Approval API",
          endpointUrl: "https://example.internal/api/hitl/request",
          httpMethod: "POST",
          auth: { type: "none" },
          headers: [],
          requestMappingText: "",
          metadataText: "",
          responseMode: "webhook",
          expirationPreset: "none",
          advanced: {
            retryEnabled: false,
            maxAttempts: 3,
            retryDelaySeconds: 5,
          },
        },
        channel: "dashboard",
        assigneeRole: "manager",
        runtime: {
          status: "waiting",
          request: {
            interruptId: "manager_approval",
            message: "Please review this time off request.",
            payload: { days: 3, reason: "family trip" },
            responseSchema: TIME_OFF_DECISION_SCHEMA,
          },
          waitingSince: new Date(Date.now() - 47 * 60_000).toISOString(),
        },
      },
    },
    {
      id: "hitl-rerun-waiting",
      type: "hitl",
      position: { x: 80, y: 520 },
      data: {
        label: "Human review",
        name: "human_review",
        message:
          "Please review the following draft email and provide 'approve', 'reject', or feedback to revise.",
        interruptId: "human_review",
        interruptMode: "custom",
        responseType: "text",
        responseSchemaName: null,
        responseSchema: null,
        rerunOnResume: true,
        conditional: false,
        routes: [
          { id: "approved", route: "approved", label: "Approved" },
          { id: "rejected", route: "rejected", label: "Rejected" },
          { id: "revise", route: "revise", label: "Revise" },
        ],
        targetSystem: "internal",
        internalTarget: {
          recipientType: "user",
          userRef: "user_67890",
          displayName: "Alex Chen",
          email: "alex@example.com",
        },
        channel: "chat",
        runtime: {
          status: "waiting",
          request: {
            interruptId: "human_review",
            message:
              "Please review the following draft email and provide 'approve', 'reject', or feedback to revise.\n\n---\nDear Customer,\n\nThank you for your patience...\n---",
          },
          waitingSince: new Date(Date.now() - 18 * 60_000).toISOString(),
          attempt: 2,
        },
      },
    },
    {
      id: "hitl-rerun-resolved",
      type: "hitl",
      position: { x: 520, y: 520 },
      data: {
        label: "Human review (resolved)",
        name: "human_review",
        message: "Please review the draft email.",
        interruptId: "human_review",
        interruptMode: "custom",
        responseType: "text",
        responseSchemaName: null,
        responseSchema: null,
        rerunOnResume: true,
        conditional: false,
        routes: [
          { id: "approved", route: "approved", label: "Approved" },
          { id: "rejected", route: "rejected", label: "Rejected" },
          { id: "revise", route: "revise", label: "Revise" },
        ],
        targetSystem: "internal",
        internalTarget: {
          recipientType: "user",
          userRef: "user_67890",
          displayName: "Alex Chen",
          email: "alex@example.com",
        },
        channel: "chat",
        runtime: {
          status: "resolved",
          request: {
            interruptId: "human_review",
            message: "Please review the draft email.",
          },
          response: "Please make the opening warmer and mention the discount sooner.",
          routeTaken: "revise",
        },
      },
    },
  ];
}
