// Trace data model — mirrors backend/agent/schemas.py exactly so the dashboard
// can replay any run the agent exports to public/traces/*.json.

export type StepType =
  | "thought"
  | "tool_call"
  | "observation"
  | "recovery"
  | "security"
  | "reflection"
  | "answer";

export type RunStatus = "running" | "completed" | "needs_review" | "failed";

export type RecoveryLayer =
  | "retry"
  | "fallback"
  | "circuit_breaker"
  | "validator"
  | "human_in_the_loop"
  | "fatal";

export interface RecoveryInfo {
  layer: RecoveryLayer | string;
  attempt?: number;
  provider?: string;
  from?: string;
  to?: string;
  tool?: string;
  state?: string;
  detail?: string;
  delay_ms?: number;
  // security (Layer 0) — injection patterns that fired
  patterns?: string[];
  // reflection — whether the self-critique passed and which checks ran
  passed?: boolean;
  checks?: Record<string, boolean>;
}

// Derived run economics — cost, latency, token split, recovery breakdown.
export interface Economics {
  costUsd: number;
  p50LatencyMs: number;
  p95LatencyMs: number;
  toolHops: number;
  tokensByProvider: Record<string, number>;
  /** "measured" = real per-provider split; "lead-chain estimate" = approximated. */
  tokenAttribution?: "measured" | "lead-chain estimate";
  recoveryByLayer: Record<string, number>;
  recoveryCount: number;
}

export interface Step {
  index: number;
  type: StepType;
  offset_ms: number;
  title?: string;
  content?: string;
  tool?: string;
  tool_input?: Record<string, unknown>;
  tool_output?: string;
  duration_ms?: number;
  recovery?: RecoveryInfo;
  tokens?: Record<string, number>;
  error?: string;
}

export interface Trace {
  id: string;
  task: string;
  model: string;
  status: RunStatus;
  createdAt: string;
  durationMs: number;
  tokens: { input: number; output: number };
  stats: {
    steps: number;
    tool_calls: number;
    recoveries: number;
    reflections?: number;
    iterations?: number;
  };
  providersUsed: string[];
  economics?: Economics;
  report: string;
  steps: Step[];
}

export interface TraceIndexEntry {
  id: string;
  slug: string;
  file: string;
  task: string;
  model: string;
  status: RunStatus;
  durationMs: number;
  createdAt: string;
  stats: Trace["stats"];
  providersUsed: string[];
  economics?: Economics;
}

export interface TraceIndex {
  traces: TraceIndexEntry[];
}

// Eval harness summary (dashboard/public/evals.json).
export interface EvalResult {
  task_id: string;
  task: string;
  passed: boolean;
  aggregate: number;
  status: RunStatus;
}

export interface EvalSummary {
  generatedAt: string;
  tasks: number;
  passed: number;
  passRate: number;
  meanAggregate: number;
  totalCostUsd: number;
  costPerSuccessfulTaskUsd: number;
  judgeUsed: boolean;
  results: EvalResult[];
}
