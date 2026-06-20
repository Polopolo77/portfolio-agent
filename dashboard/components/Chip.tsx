import type { ReactNode } from "react";

export function Chip({
  icon,
  label,
  value,
  color,
  title,
}: {
  icon?: ReactNode;
  label?: string;
  value: ReactNode;
  color?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--border)] bg-[var(--surface)] px-2 py-1 text-xs text-[var(--text-dim)]"
    >
      {icon ? (
        <span className="flex items-center" style={{ color: color ?? "var(--text-dim)" }}>
          {icon}
        </span>
      ) : null}
      {label ? <span className="text-[var(--muted)]">{label}</span> : null}
      <span
        className="font-medium"
        style={{ color: color ?? "var(--text)", fontFamily: "var(--font-mono)" }}
      >
        {value}
      </span>
    </span>
  );
}

export function StatusBadge({
  color,
  label,
  pulse = false,
}: {
  color: string;
  label: string;
  pulse?: boolean;
}) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-[6px] px-2 py-1 text-xs font-medium"
      style={{ color, backgroundColor: `color-mix(in oklab, ${color} 14%, transparent)` }}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${pulse ? "status-pulse" : ""}`}
        style={{ backgroundColor: color, color }}
      />
      {label}
    </span>
  );
}
