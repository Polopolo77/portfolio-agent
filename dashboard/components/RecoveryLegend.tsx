"use client";

import {
  GitFork,
  Lightbulb,
  RefreshCw,
  ShieldCheck,
  ShieldX,
  UserRoundCheck,
  ZapOff,
} from "lucide-react";

const LAYERS = [
  { n: 0, icon: ShieldX, name: "Injection guard", desc: "Untrusted tool output is scanned for prompt injection and delimited before re-entering the model.", accent: "var(--err)" },
  { n: 1, icon: RefreshCw, name: "Retry + backoff", desc: "Exponential backoff with jitter on every model & tool call." },
  { n: 2, icon: GitFork, name: "Provider fallback", desc: "Sonnet → Haiku → OpenRouter when a provider is exhausted." },
  { n: 3, icon: ZapOff, name: "Circuit breaker", desc: "Per-tool breaker opens after repeated failures, then cools down." },
  { n: 4, icon: ShieldCheck, name: "Schema validator", desc: "Bad tool arguments are rejected and the model is re-prompted." },
  { n: 5, icon: UserRoundCheck, name: "Human-in-the-loop", desc: "Unresolvable runs stop cleanly and flag for review." },
];

const EXTRA = {
  icon: Lightbulb,
  name: "Self-critique gate",
  desc: "Before finalizing, the draft report is reflected on for sourcing & grounding; a weak draft gets one corrective pass.",
};

export function RecoveryLegend() {
  return (
    <div className="rounded-[var(--radius-ctrl)] border border-[var(--border)] bg-[var(--surface)] p-3">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
        Defense &amp; recovery layers
      </p>
      <ul className="flex flex-col gap-2">
        {LAYERS.map((l) => {
          const Icon = l.icon;
          const accent = l.accent ?? "var(--warn)";
          return (
            <li key={l.n} className="flex items-start gap-2.5">
              <span
                className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-[6px] border border-[var(--border)]"
                style={{ color: accent }}
              >
                <Icon size={11} />
              </span>
              <div className="leading-tight">
                <p className="text-[12px] font-medium text-[var(--text)]">
                  <span className="font-[family-name:var(--font-mono)] text-[var(--muted)]">
                    {l.n}.
                  </span>{" "}
                  {l.name}
                </p>
                <p className="text-[11px] leading-snug text-[var(--text-dim)]">{l.desc}</p>
              </div>
            </li>
          );
        })}
      </ul>
      <div className="mt-2.5 flex items-start gap-2.5 border-t border-[var(--border)] pt-2.5">
        <span
          className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-[6px] border border-[var(--border)]"
          style={{ color: "var(--accent)" }}
        >
          <EXTRA.icon size={11} />
        </span>
        <div className="leading-tight">
          <p className="text-[12px] font-medium text-[var(--text)]">{EXTRA.name}</p>
          <p className="text-[11px] leading-snug text-[var(--text-dim)]">{EXTRA.desc}</p>
        </div>
      </div>
    </div>
  );
}
