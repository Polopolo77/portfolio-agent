import type { RecoveryLayer, RunStatus, StepType } from "./types";

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)}s`;
  const m = Math.floor(s / 60);
  return `${m}m ${Math.round(s % 60)}s`;
}

export function formatTokens(n: number): string {
  if (n < 1000) return `${n}`;
  return `${(n / 1000).toFixed(1)}k`;
}

export function formatClock(ms: number): string {
  const total = Math.floor(ms / 1000);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

// status -> semantic color token (see DESIGN.md)
export const STATUS_META: Record<
  RunStatus,
  { label: string; color: string; dot: string }
> = {
  running: { label: "Running", color: "var(--info)", dot: "var(--info)" },
  completed: { label: "Completed", color: "var(--ok)", dot: "var(--ok)" },
  needs_review: { label: "Needs review", color: "var(--warn)", dot: "var(--warn)" },
  failed: { label: "Failed", color: "var(--err)", dot: "var(--err)" },
};

export const STEP_META: Record<
  StepType,
  { label: string; color: string }
> = {
  thought: { label: "Thought", color: "var(--accent)" },
  tool_call: { label: "Tool call", color: "var(--info)" },
  observation: { label: "Observation", color: "var(--text-dim)" },
  recovery: { label: "Recovery", color: "var(--warn)" },
  security: { label: "Security", color: "var(--err)" },
  reflection: { label: "Reflection", color: "var(--accent)" },
  answer: { label: "Answer", color: "var(--ok)" },
};

export const LAYER_LABEL: Record<RecoveryLayer | string, string> = {
  retry: "retry · backoff",
  fallback: "provider fallback",
  circuit_breaker: "circuit breaker",
  validator: "schema validator",
  human_in_the_loop: "human-in-the-loop",
  input_guard: "injection guard",
  reflection: "self-critique",
  fatal: "fatal",
};

// USD cost: sub-cent shows 4 decimals, otherwise fewer.
export function formatCost(usd: number): string {
  if (usd <= 0) return "$0";
  if (usd < 0.01) return `$${usd.toFixed(4)}`;
  if (usd < 1) return `$${usd.toFixed(3)}`;
  return `$${usd.toFixed(2)}`;
}

export function prettyJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}
