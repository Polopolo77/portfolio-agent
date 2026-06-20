"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

export function ToolWell({
  label,
  labelColor,
  body,
  meta,
}: {
  label: string;
  labelColor: string;
  body: string;
  meta?: string;
}) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(body);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      /* clipboard unavailable — non-fatal */
    }
  };

  return (
    <div className="group relative overflow-hidden rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface-2)]">
      <div className="flex items-center justify-between border-b border-[var(--border)] px-3 py-1.5">
        <span
          className="rounded-[4px] px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider"
          style={{
            color: labelColor,
            backgroundColor: `color-mix(in oklab, ${labelColor} 14%, transparent)`,
          }}
        >
          {label}
        </span>
        <div className="flex items-center gap-2">
          {meta ? (
            <span className="font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)]">
              {meta}
            </span>
          ) : null}
          <button
            onClick={copy}
            aria-label="Copy"
            className="focus-ring flex h-6 w-6 items-center justify-center rounded-[6px] text-[var(--muted)] opacity-0 transition hover:bg-[var(--surface)] hover:text-[var(--text)] group-hover:opacity-100"
          >
            {copied ? <Check size={13} /> : <Copy size={13} />}
          </button>
        </div>
      </div>
      <pre className="overflow-x-auto px-3 py-2.5 font-[family-name:var(--font-mono)] text-[12.5px] leading-relaxed text-[var(--text-dim)]">
        <code>{body}</code>
      </pre>
    </div>
  );
}
