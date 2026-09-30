import type { InternalTargetConfig } from "../../types/hitl";

/**
 * Placeholder directory for the builder user picker.
 * This app has no user-directory API; do not treat these refs as live accounts.
 */
export const MOCK_INTERNAL_USERS: InternalTargetConfig[] = [
  {
    recipientType: "user",
    userRef: "user_12345",
    displayName: "Jane Smith",
    email: "jane@example.com",
  },
  {
    recipientType: "user",
    userRef: "user_67890",
    displayName: "Alex Chen",
    email: "alex@example.com",
  },
  {
    recipientType: "user",
    userRef: "user_24680",
    displayName: "Priya Patel",
    email: "priya@example.com",
  },
  {
    recipientType: "user",
    userRef: "user_13579",
    displayName: "Marcus Lee",
    email: "marcus@example.com",
  },
];

export function findMockInternalUser(
  userRef: string,
): InternalTargetConfig | undefined {
  return MOCK_INTERNAL_USERS.find((user) => user.userRef === userRef);
}
