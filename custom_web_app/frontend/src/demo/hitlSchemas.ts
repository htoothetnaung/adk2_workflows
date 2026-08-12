export const TIME_OFF_DECISION_SCHEMA = {
  properties: {
    approved: {
      type: "boolean",
      description: "Whether the time off is approved.",
    },
    approved_days: {
      type: "integer",
      description: "Number of days approved.",
    },
  },
  required: ["approved"],
  title: "TimeOffDecision",
};
