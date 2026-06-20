"use client";

import { ChevronRight } from "lucide-react";
import type { TraceIndexEntry } from "@/lib/types";
import { STATUS_META, formatDuration } from "@/lib/format";

export function RunList({
  entries,
  selectedId,
  onSelect,
}: {
  entries: TraceIndexEntry[];
  selectedId: string | null;
  onSelect: (slug: string) => void;
}) {
  return (
    <nav className="flex flex-col gap-1.5" aria-label="Saved runs">
      <p className="px-1 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
        Saved runs · {entries.length}
      </p>
      {entries.map((e) => {
        const status = STATUS_META[e.status];
        const active = e.id === selectedId;
        return (
          <button
            key={e.id}
            onClick={() => onSelect(e.slug)}
            aria-current={active}
            className={`focus-ring group relative flex flex-col gap-1.5 overflow-hidden rounded-[var(--radius-ctrl)] border px-3 py-2.5 text-left transition-colors duration-200 ${
              active
                ? "border-[var(--border-strong)] bg-[var(--surface-2)]"
                : "border-transparent hover:border-[var(--border)] hover:bg-[var(--surface)]"
            }`}
          >
            {active ? (
              <span
                aria-hidden
                className="absolute inset-y-1.5 left-0 w-[3px] rounded-full bg-[var(--accent)]"
              />
            ) : null}
            <div className="flex items-center gap-2">
              <span
                className="h-1.5 w-1.5 shrink-0 rounded-full"
                style={{ backgroundColor: status.dot }}
              />
              <span
                className={`line-clamp-2 text-[13px] leading-snug ${
                  active ? "text-[var(--text)]" : "text-[var(--text-dim)] group-hover:text-[var(--text)]"
                }`}
              >
                {e.task}
              </span>
              <ChevronRight
                size={14}
                className={`ml-auto shrink-0 self-start text-[var(--muted)] transition ${
                  active ? "opacity-100" : "opacity-0 group-hover:opacity-100"
                }`}
              />
            </div>
            <div className="flex items-center gap-2 pl-3.5 font-[family-name:var(--font-mono)] text-[10.5px] text-[var(--muted)]">
              <span style={{ color: status.color }}>{status.label}</span>
              <span>·</span>
              <span>{e.stats.steps} steps</span>
              <span>·</span>
              <span>{formatDuration(e.durationMs)}</span>
            </div>
          </button>
        );
      })}
    </nav>
  );
}
