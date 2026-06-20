"use client";

import {
  Brain,
  Eye,
  FileCheck2,
  GitFork,
  Lightbulb,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
  UserRoundCheck,
  Wrench,
  ZapOff,
  CircleDot,
  type LucideIcon,
} from "lucide-react";
import type { Step, StepType } from "@/lib/types";
import { LAYER_LABEL, formatDuration, prettyJson } from "@/lib/format";
import { ToolWell } from "./ToolWell";

const TYPE_ICON: Record<StepType, LucideIcon> = {
  thought: Brain,
  tool_call: Wrench,
  observation: Eye,
  recovery: ShieldAlert,
  security: ShieldX,
  reflection: Lightbulb,
  answer: FileCheck2,
};

const TYPE_COLOR: Record<StepType, string> = {
  thought: "var(--accent)",
  tool_call: "var(--info)",
  observation: "var(--text-dim)",
  recovery: "var(--warn)",
  security: "var(--err)",
  reflection: "var(--accent)",
  answer: "var(--ok)",
};

const LAYER_ICON: Record<string, LucideIcon> = {
  retry: RefreshCw,
  fallback: GitFork,
  circuit_breaker: ZapOff,
  validator: ShieldCheck,
  human_in_the_loop: UserRoundCheck,
  input_guard: ShieldX,
  reflection: Lightbulb,
  fatal: ShieldAlert,
};

function isErrorOutput(out?: string): boolean {
  if (!out) return false;
  return /\[(error|tool error|validation error|circuit open)\]|unavailable|failed|unknown tool/i.test(
    out,
  );
}

export function StepCard({
  step,
  active,
  dimmed,
}: {
  step: Step;
  active: boolean;
  dimmed: boolean;
}) {
  const Icon = TYPE_ICON[step.type] ?? CircleDot;
  const color = TYPE_COLOR[step.type] ?? "var(--text-dim)";

  return (
    <div
      className={`step-enter relative pl-12 transition-opacity duration-300 ${
        dimmed ? "opacity-40" : "opacity-100"
      }`}
    >
      {/* timeline node */}
      <span
        className={`absolute left-[10px] top-1 flex h-7 w-7 items-center justify-center rounded-[8px] border ${
          active ? "pulse-ring" : ""
        }`}
        style={{
          color,
          borderColor: active ? color : "var(--border)",
          backgroundColor: `color-mix(in oklab, ${color} ${active ? 18 : 10}%, var(--surface))`,
        }}
      >
        <Icon size={15} strokeWidth={2} />
      </span>

      <div
        className={`rounded-[var(--radius-card)] border bg-[var(--surface)] p-3.5 shadow-[var(--shadow-1)] transition-colors ${
          active ? "border-[var(--border-strong)]" : "border-[var(--border)]"
        }`}
        style={active ? { backgroundColor: "var(--accent-soft)" } : undefined}
      >
        {step.type === "recovery" ? (
          <RecoveryBody step={step} />
        ) : step.type === "security" ? (
          <SecurityBody step={step} />
        ) : step.type === "reflection" ? (
          <ReflectionBody step={step} />
        ) : step.type === "tool_call" ? (
          <ToolCallBody step={step} />
        ) : step.type === "observation" ? (
          <ObservationBody step={step} />
        ) : (
          <TextBody step={step} color={color} />
        )}
      </div>
    </div>
  );
}

function Header({
  title,
  color,
  badge,
}: {
  title: string;
  color: string;
  badge?: string;
}) {
  return (
    <div className="mb-1 flex items-center gap-2">
      <span className="text-[10px] font-semibold uppercase tracking-wider" style={{ color }}>
        {title}
      </span>
      {badge ? (
        <span className="font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)]">
          {badge}
        </span>
      ) : null}
    </div>
  );
}

function TextBody({ step, color }: { step: Step; color: string }) {
  const label = step.type === "answer" ? "Final answer" : "Thought";
  return (
    <>
      <Header title={label} color={color} />
      {step.type === "answer" && step.title ? (
        <p className="mb-1 text-sm font-semibold text-[var(--text)]">{step.title}</p>
      ) : null}
      <p className="text-[13.5px] leading-relaxed text-[var(--text-dim)]">
        {step.type === "answer"
          ? "Report written and persisted to memory — see the full report below."
          : step.content}
      </p>
    </>
  );
}

function ToolCallBody({ step }: { step: Step }) {
  return (
    <>
      <Header title="Tool call" color="var(--info)" badge={step.tool} />
      <ToolWell
        label="input"
        labelColor="var(--info)"
        body={prettyJson(step.tool_input ?? {})}
      />
    </>
  );
}

function ObservationBody({ step }: { step: Step }) {
  const err = isErrorOutput(step.tool_output) || !!step.error;
  return (
    <>
      <Header
        title="Observation"
        color={err ? "var(--err)" : "var(--ok)"}
        badge={step.tool}
      />
      <ToolWell
        label={err ? "error" : "output"}
        labelColor={err ? "var(--err)" : "var(--ok)"}
        body={step.tool_output ?? step.error ?? "(empty)"}
        meta={step.duration_ms != null ? formatDuration(step.duration_ms) : undefined}
      />
    </>
  );
}

function RecoveryBody({ step }: { step: Step }) {
  const layer = step.recovery?.layer ?? "recovery";
  const LayerIcon = LAYER_ICON[layer] ?? ShieldAlert;
  const label = LAYER_LABEL[layer] ?? layer;
  return (
    <div className="border-l-2 border-[var(--warn)] pl-3">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--warn)]">
          Recovery
        </span>
        <span
          className="inline-flex items-center gap-1 rounded-[4px] px-1.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] font-medium uppercase"
          style={{
            color: "var(--warn)",
            backgroundColor: "color-mix(in oklab, var(--warn) 14%, transparent)",
          }}
        >
          <LayerIcon size={11} />
          {label}
        </span>
        {step.recovery?.attempt ? (
          <span className="font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)]">
            attempt {step.recovery.attempt}
          </span>
        ) : null}
      </div>
      <p className="text-[13px] font-medium text-[var(--text)]">{step.title}</p>
      <p className="mt-0.5 text-[12.5px] leading-relaxed text-[var(--text-dim)]">
        {step.content}
      </p>
    </div>
  );
}

function SecurityBody({ step }: { step: Step }) {
  const patterns = step.recovery?.patterns ?? [];
  return (
    <div className="border-l-2 border-[var(--err)] pl-3">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--err)]">
          Security · Layer 0
        </span>
        <span
          className="inline-flex items-center gap-1 rounded-[4px] px-1.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] font-medium uppercase"
          style={{
            color: "var(--err)",
            backgroundColor: "color-mix(in oklab, var(--err) 14%, transparent)",
          }}
        >
          <ShieldX size={11} />
          injection guard
        </span>
      </div>
      <p className="text-[13px] font-medium text-[var(--text)]">{step.title}</p>
      <p className="mt-0.5 text-[12.5px] leading-relaxed text-[var(--text-dim)]">
        {step.content}
      </p>
      {patterns.length > 0 ? (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {patterns.map((p) => (
            <span
              key={p}
              className="rounded-[4px] bg-[color-mix(in_oklab,var(--err)_10%,transparent)] px-1.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] text-[var(--err)]"
            >
              {p}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function ReflectionBody({ step }: { step: Step }) {
  const passed = step.recovery?.passed ?? true;
  const checks = step.recovery?.checks ?? {};
  const color = passed ? "var(--ok)" : "var(--warn)";
  return (
    <div className="border-l-2 pl-3" style={{ borderColor: color }}>
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider" style={{ color }}>
          Reflection
        </span>
        <span
          className="inline-flex items-center gap-1 rounded-[4px] px-1.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px] font-medium uppercase"
          style={{ color, backgroundColor: `color-mix(in oklab, ${color} 14%, transparent)` }}
        >
          <Lightbulb size={11} />
          {passed ? "self-critique passed" : "revision requested"}
        </span>
      </div>
      <p className="text-[13px] font-medium text-[var(--text)]">{step.title}</p>
      <p className="mt-0.5 text-[12.5px] leading-relaxed text-[var(--text-dim)]">
        {step.content}
      </p>
      {Object.keys(checks).length > 0 ? (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {Object.entries(checks).map(([name, ok]) => (
            <span
              key={name}
              className="rounded-[4px] px-1.5 py-0.5 font-[family-name:var(--font-mono)] text-[10px]"
              style={{
                color: ok ? "var(--ok)" : "var(--warn)",
                backgroundColor: `color-mix(in oklab, ${ok ? "var(--ok)" : "var(--warn)"} 10%, transparent)`,
              }}
            >
              {ok ? "✓" : "✗"} {name}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}
