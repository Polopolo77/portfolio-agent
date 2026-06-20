"use client";

import {
  Clock,
  Coins,
  Cpu,
  Layers,
  ShieldAlert,
  Wrench,
} from "lucide-react";
import type { Trace } from "@/lib/types";
import { STATUS_META, formatDuration, formatTokens } from "@/lib/format";
import { Chip, StatusBadge } from "./Chip";

export function RunHeader({ trace }: { trace: Trace }) {
  const status = STATUS_META[trace.status];
  const totalTokens = trace.tokens.input + trace.tokens.output;

  return (
    <header className="flex flex-col gap-3 border-b border-[var(--border)] pb-4">
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-center gap-2 font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)]">
          <span className="rounded-[4px] bg-[var(--surface-2)] px-1.5 py-0.5">
            {trace.id}
          </span>
        </div>
        <StatusBadge
          color={status.color}
          label={status.label}
          pulse={trace.status === "running"}
        />
      </div>

      <h1 className="text-[22px] font-semibold leading-snug text-[var(--text)]">
        {trace.task}
      </h1>

      <div className="flex flex-wrap items-center gap-2">
        <Chip
          icon={<Cpu size={13} />}
          value={trace.model}
          color="var(--accent)"
          title="Primary model"
        />
        <Chip icon={<Clock size={13} />} value={formatDuration(trace.durationMs)} />
        <Chip
          icon={<Layers size={13} />}
          label="steps"
          value={trace.stats.steps}
        />
        <Chip
          icon={<Wrench size={13} />}
          label="tools"
          value={trace.stats.tool_calls}
        />
        <Chip
          icon={<ShieldAlert size={13} />}
          label="recoveries"
          value={trace.stats.recoveries}
          color={trace.stats.recoveries > 0 ? "var(--warn)" : undefined}
        />
        <Chip
          icon={<Coins size={13} />}
          label="tokens"
          value={formatTokens(totalTokens)}
          title={`${trace.tokens.input} in · ${trace.tokens.output} out`}
        />
      </div>

      {trace.providersUsed.length > 1 ? (
        <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-dim)]">
          <span className="text-[var(--muted)]">provider chain:</span>
          {trace.providersUsed.map((p, i) => (
            <span key={p} className="flex items-center gap-1.5">
              {i > 0 ? <span className="text-[var(--muted)]">→</span> : null}
              <span className="font-[family-name:var(--font-mono)]">{p}</span>
            </span>
          ))}
        </div>
      ) : null}
    </header>
  );
}
