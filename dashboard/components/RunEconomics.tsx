"use client";

import { Coins, Gauge, Layers3, ShieldAlert } from "lucide-react";
import type { Economics } from "@/lib/types";
import { LAYER_LABEL, formatCost, formatDuration, formatTokens } from "@/lib/format";

/**
 * Run economics — the headline numbers an operator probes: $/run, tail latency,
 * token split by provider, and recovery events by layer. All derived from the
 * Step trace the agent already emits.
 */
export function RunEconomics({ economics }: { economics?: Economics }) {
  if (!economics) return null;

  const layers = Object.entries(economics.recoveryByLayer ?? {});
  const providers = Object.entries(economics.tokensByProvider ?? {});

  return (
    <section className="rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-3.5 shadow-[var(--shadow-1)]">
      <p className="mb-3 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
        <Gauge size={13} className="text-[var(--accent)]" />
        Run economics
      </p>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Metric
          icon={<Coins size={13} />}
          label="cost"
          value={formatCost(economics.costUsd)}
          title="Estimated USD cost from the per-model price table"
          accent="var(--accent)"
        />
        <Metric
          icon={<Gauge size={13} />}
          label="p50 latency"
          value={formatDuration(Math.round(economics.p50LatencyMs))}
          title="Median tool-hop latency"
        />
        <Metric
          icon={<Gauge size={13} />}
          label="p95 latency"
          value={formatDuration(Math.round(economics.p95LatencyMs))}
          title="95th-percentile tool-hop latency"
        />
        <Metric
          icon={<Layers3 size={13} />}
          label="tool hops"
          value={economics.toolHops}
          title="Number of tool observations in this run"
        />
      </div>

      {providers.length > 0 ? (
        <div className="mt-3 border-t border-[var(--border)] pt-3">
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            tokens by provider
            {economics.tokenAttribution === "lead-chain estimate" ? (
              <span
                className="ml-1.5 font-normal normal-case tracking-normal text-[var(--text-dim)]"
                title="No per-turn attribution available; the run total is credited to the lead provider."
              >
                (lead-chain estimate)
              </span>
            ) : null}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {providers.map(([name, toks]) => (
              <span
                key={name}
                className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--border)] px-2 py-1 text-[11px]"
              >
                <span className="font-[family-name:var(--font-mono)] text-[var(--text-dim)]">
                  {name}
                </span>
                <span className="font-[family-name:var(--font-mono)] font-medium text-[var(--text)]">
                  {formatTokens(toks)}
                </span>
              </span>
            ))}
          </div>
        </div>
      ) : null}

      {layers.length > 0 ? (
        <div className="mt-3 border-t border-[var(--border)] pt-3">
          <p className="mb-1.5 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            <ShieldAlert size={11} className="text-[var(--warn)]" />
            recovery events by layer
          </p>
          <div className="flex flex-wrap gap-1.5">
            {layers.map(([layer, n]) => (
              <span
                key={layer}
                className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--border)] bg-[color-mix(in_oklab,var(--warn)_6%,var(--surface))] px-2 py-1 text-[11px]"
              >
                <span className="text-[var(--text-dim)]">{LAYER_LABEL[layer] ?? layer}</span>
                <span className="font-[family-name:var(--font-mono)] font-medium text-[var(--warn)]">
                  {n}×
                </span>
              </span>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}

function Metric({
  icon,
  label,
  value,
  title,
  accent,
}: {
  icon: React.ReactNode;
  label: string;
  value: React.ReactNode;
  title?: string;
  accent?: string;
}) {
  return (
    <div title={title} className="flex flex-col gap-0.5">
      <span className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-[var(--muted)]">
        <span style={{ color: accent ?? "var(--text-dim)" }}>{icon}</span>
        {label}
      </span>
      <span
        className="font-[family-name:var(--font-mono)] text-[16px] font-semibold"
        style={{ color: accent ?? "var(--text)" }}
      >
        {value}
      </span>
    </div>
  );
}
