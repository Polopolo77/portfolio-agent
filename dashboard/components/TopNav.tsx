"use client";

import { Code2, Radio } from "lucide-react";
import { Brand } from "./Brand";
import { ThemeToggle } from "./ThemeToggle";

export function TopNav({ live }: { live: boolean }) {
  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[color-mix(in_oklab,var(--surface)_80%,transparent)] backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1280px] items-center gap-3 px-4 sm:px-5">
        <div className="flex min-w-0 items-center gap-2.5">
          <Brand size={24} />
          <div className="flex min-w-0 flex-col leading-none">
            <span className="truncate text-[13.5px] font-semibold text-[var(--text)]">
              Research Assistant
            </span>
            <span className="text-[11px] text-[var(--muted)]">Agent run replay</span>
          </div>
        </div>

        <span className="ml-1 hidden rounded-[6px] border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1 font-[family-name:var(--font-mono)] text-[10.5px] text-[var(--text-dim)] md:inline">
          ReAct · from scratch · no LangChain
        </span>

        <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
          <span
            className="inline-flex items-center gap-1.5 rounded-[6px] px-2 py-1 text-[11px] font-medium"
            style={{
              color: live ? "var(--info)" : "var(--text-dim)",
              backgroundColor: live
                ? "color-mix(in oklab, var(--info) 14%, transparent)"
                : "var(--surface-2)",
            }}
            title={live ? "Backend connected — live runs enabled" : "Replaying committed traces"}
          >
            <Radio size={12} />
            {live ? "Live" : "Replay"}
          </span>
          <ThemeToggle />
          <a
            href="https://github.com/Polopolo77/portfolio-agent"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Source on GitHub"
            className="focus-ring flex h-8 w-8 items-center justify-center rounded-[var(--radius-ctrl)] text-[var(--text-dim)] transition-colors duration-200 hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
          >
            <Code2 size={16} />
          </a>
        </div>
      </div>
    </header>
  );
}
