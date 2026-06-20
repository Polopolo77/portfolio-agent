"use client";

import { Loader2, Send, Square } from "lucide-react";
import { useState } from "react";

export function LiveRunForm({
  running,
  onSubmit,
  onStop,
}: {
  running: boolean;
  onSubmit: (task: string) => void;
  onStop: () => void;
}) {
  const [task, setTask] = useState("");

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (task.trim() && !running) onSubmit(task.trim());
      }}
      className="flex flex-col gap-2 rounded-[var(--radius-ctrl)] border border-[var(--border)] bg-[var(--surface)] p-2.5"
    >
      <label className="text-[11px] font-semibold uppercase tracking-wider text-[var(--info)]">
        New live run
      </label>
      <textarea
        value={task}
        onChange={(e) => setTask(e.target.value)}
        placeholder="Ask the agent a research question…"
        rows={2}
        disabled={running}
        className="focus-ring resize-none rounded-[6px] border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 text-[13px] text-[var(--text)] placeholder:text-[var(--muted)]"
      />
      {running ? (
        <button
          type="button"
          onClick={onStop}
          className="focus-ring flex items-center justify-center gap-1.5 rounded-[6px] border border-[var(--border)] py-1.5 text-[12px] font-medium text-[var(--err)] transition hover:bg-[var(--surface-2)]"
        >
          <Square size={13} /> Stop
        </button>
      ) : (
        <button
          type="submit"
          disabled={!task.trim()}
          className="focus-ring flex items-center justify-center gap-1.5 rounded-[6px] bg-[var(--accent)] py-1.5 text-[12px] font-medium text-[var(--on-accent)] shadow-[var(--shadow-1)] transition-colors duration-200 hover:bg-[var(--accent-hover)] disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
        >
          {running ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
          Run agent
        </button>
      )}
    </form>
  );
}
