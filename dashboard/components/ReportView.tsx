"use client";

import { FileText, Lock } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Trace } from "@/lib/types";

export function ReportView({
  trace,
  revealed,
}: {
  trace: Trace;
  revealed: boolean;
}) {
  return (
    <section className="rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-1)]">
      <div className="flex items-center gap-2 border-b border-[var(--border)] px-4 py-2.5">
        <FileText size={14} className="text-[var(--ok)]" />
        <h2 className="text-[13px] font-semibold text-[var(--text)]">Final report</h2>
        <span className="ml-auto font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)]">
          write_report
        </span>
      </div>
      <div className="p-5">
        {revealed ? (
          <div className="report fade-in max-w-none text-sm">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {trace.report}
            </ReactMarkdown>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center gap-2.5 py-10 text-center">
            <span className="flex h-9 w-9 items-center justify-center rounded-[10px] border border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)]">
              <Lock size={16} />
            </span>
            <p className="max-w-[30ch] text-[13px] text-[var(--text-dim)]">
              The report is written once the agent calls{" "}
              <code className="font-[family-name:var(--font-mono)] text-[var(--text)]">
                write_report
              </code>
              .
            </p>
            <p className="text-[12px] text-[var(--muted)]">
              Play the run to reveal it.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
