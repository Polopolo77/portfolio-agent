"use client";

import { useEffect, useState } from "react";
import { BadgeCheck, FlaskConical, XCircle } from "lucide-react";
import type { EvalSummary } from "@/lib/types";
import { formatCost } from "@/lib/format";

/**
 * Eval scorecard — surfaces the offline eval harness results
 * (dashboard/public/evals.json) as a headline pass-rate badge plus a per-task
 * table. This is the "do you evaluate your agent?" answer, made visible.
 */
export function EvalScorecard() {
  const [summary, setSummary] = useState<EvalSummary | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetch("/evals.json")
      .then((r) => (r.ok ? (r.json() as Promise<EvalSummary>) : Promise.reject()))
      .then((d) => !cancelled && setSummary(d))
      .catch(() => !cancelled && setMissing(true));
    return () => {
      cancelled = true;
    };
  }, []);

  if (missing) return null;

  if (!summary) {
    return <div className="skeleton h-40 rounded-[var(--radius-card)]" />;
  }

  const pct = Math.round(summary.passRate * 100);

  return (
    <section className="rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-3.5 shadow-[var(--shadow-1)]">
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
          <FlaskConical size={13} className="text-[var(--accent)]" />
          Eval harness
        </p>
        <span
          className="inline-flex items-center gap-1.5 rounded-[6px] px-2 py-1 text-xs font-medium"
          style={{
            color: pct >= 80 ? "var(--ok)" : "var(--warn)",
            backgroundColor: `color-mix(in oklab, ${pct >= 80 ? "var(--ok)" : "var(--warn)"} 14%, transparent)`,
          }}
        >
          <BadgeCheck size={13} />
          {summary.passed}/{summary.tasks} passed · {pct}%
        </span>
      </div>

      <div className="mb-3 grid grid-cols-3 gap-3 text-center">
        <Stat label="mean score" value={summary.meanAggregate.toFixed(2)} />
        <Stat label="total cost" value={formatCost(summary.totalCostUsd)} />
        <Stat label="$/successful task" value={formatCost(summary.costPerSuccessfulTaskUsd)} />
      </div>

      <ul className="flex flex-col gap-1">
        {summary.results.map((r) => (
          <li
            key={r.task_id}
            className="flex items-center gap-2 rounded-[6px] border border-[var(--border)] px-2 py-1.5 text-[12px]"
          >
            {r.passed ? (
              <BadgeCheck size={13} className="shrink-0 text-[var(--ok)]" />
            ) : (
              <XCircle size={13} className="shrink-0 text-[var(--err)]" />
            )}
            <span className="font-[family-name:var(--font-mono)] text-[11px] text-[var(--text-dim)]">
              {r.task_id}
            </span>
            <span className="ml-auto font-[family-name:var(--font-mono)] text-[11px] font-medium text-[var(--text)]">
              {r.aggregate.toFixed(2)}
            </span>
          </li>
        ))}
      </ul>

      <p className="mt-2.5 text-[10.5px] leading-snug text-[var(--muted)]">
        Offline, deterministic harness over a golden set — trajectory scorers (tool
        choice, step efficiency, schema-valid args, write-report-once) plus
        destination scorers (citations, completeness). Runs in CI on every PR.
        {summary.judgeUsed ? " LLM judge enabled." : ""}
      </p>
      {!summary.judgeUsed ? (
        <p className="mt-1.5 text-[10.5px] leading-snug text-[var(--text-dim)]">
          These scores measure the <strong>harness and scorers</strong> against
          deterministic mock model outputs (a regression gate, $0/CI) — not frontier
          model quality. The LLM-as-judge path grades real model output separately.
        </p>
      ) : null}
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="font-[family-name:var(--font-mono)] text-[15px] font-semibold text-[var(--text)]">
        {value}
      </span>
      <span className="text-[10px] uppercase tracking-wider text-[var(--muted)]">{label}</span>
    </div>
  );
}
