export function formatElapsed(waitingSince: string, now = Date.now()): string {
  const started = new Date(waitingSince).getTime();
  if (Number.isNaN(started)) return "waiting";

  const totalMinutes = Math.max(0, Math.floor((now - started) / 60_000));
  if (totalMinutes < 60) return `waiting ${totalMinutes}m`;

  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours < 24) return `waiting ${hours}h ${minutes}m`;

  const days = Math.floor(hours / 24);
  const remHours = hours % 24;
  return `waiting ${days}d ${remHours}h`;
}

export function isLargePayload(payload: unknown): boolean {
  try {
    return JSON.stringify(payload).length > 240;
  } catch {
    return false;
  }
}

export function summarizeResponse(response: unknown): {
  compact: string;
  expandable: boolean;
} {
  if (response === null || response === undefined) {
    return { compact: "—", expandable: false };
  }
  if (typeof response === "boolean") {
    return { compact: response ? "true" : "false", expandable: false };
  }
  if (typeof response === "string" || typeof response === "number") {
    const text = String(response);
    return {
      compact: text.length > 72 ? `${text.slice(0, 72)}…` : text,
      expandable: text.length > 72,
    };
  }
  return { compact: "object response", expandable: true };
}
