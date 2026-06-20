"use client";

import { AlertTriangle, Inbox, Loader2, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Step, Trace, TraceIndex, TraceIndexEntry } from "@/lib/types";
import { useReplay } from "@/lib/useReplay";
import { streamRun } from "@/lib/liveRun";
import { TopNav } from "./TopNav";
import { RunList } from "./RunList";
import { RunHeader } from "./RunHeader";
import { Timeline } from "./Timeline";
import { ReplayControls } from "./ReplayControls";
import { ReportView } from "./ReportView";
import { RecoveryLegend } from "./RecoveryLegend";
import { LiveRunForm } from "./LiveRunForm";
import { RunEconomics } from "./RunEconomics";
import { EvalScorecard } from "./EvalScorecard";

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL ?? "";
const LIVE_ENABLED = BACKEND.length > 0;

export function Dashboard() {
  const [index, setIndex] = useState<TraceIndexEntry[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);
  const [trace, setTrace] = useState<Trace | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const [isLive, setIsLive] = useState(false);
  const [liveRunning, setLiveRunning] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const steps = trace?.steps ?? [];
  const { state, controls } = useReplay(steps);

  // ---- load the trace index ----------------------------------------------
  useEffect(() => {
    let cancelled = false;
    fetch("/traces/index.json")
      .then((r) => {
        if (!r.ok) throw new Error(`index.json ${r.status}`);
        return r.json() as Promise<TraceIndex>;
      })
      .then((data) => {
        if (cancelled) return;
        setIndex(data.traces);
        if (data.traces[0]) void openTrace(data.traces[0].slug);
      })
      .catch((e) => !cancelled && setLoadError(String(e.message ?? e)));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- open a committed trace (replay) ------------------------------------
  const openTrace = useCallback(async (slug: string) => {
    abortRef.current?.abort();
    setLiveRunning(false);
    setIsLive(false);
    setSelectedSlug(slug);
    setTraceLoading(true);
    setTrace(null);
    try {
      const res = await fetch(`/traces/${slug}.json`);
      if (!res.ok) throw new Error(`${slug}.json ${res.status}`);
      const data = (await res.json()) as Trace;
      setTrace(data);
    } catch (e) {
      setLoadError(String((e as Error).message ?? e));
    } finally {
      setTraceLoading(false);
    }
  }, []);

  // ---- auto-play a freshly opened replay trace ----------------------------
  useEffect(() => {
    if (trace && !isLive && steps.length > 0) {
      const t = setTimeout(() => controls.play(), 350);
      return () => clearTimeout(t);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trace?.id, isLive]);

  // ---- live run against the backend ---------------------------------------
  const startLive = useCallback((task: string) => {
    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    const collected: Step[] = [];
    const base: Trace = {
      id: "run-live",
      task,
      model: "claude-sonnet-4-6 · live",
      status: "running",
      createdAt: new Date().toISOString(),
      durationMs: 0,
      tokens: { input: 0, output: 0 },
      stats: { steps: 0, tool_calls: 0, recoveries: 0 },
      providersUsed: [],
      report: "",
      steps: [],
    };
    setIsLive(true);
    setLiveRunning(true);
    setSelectedSlug(null);
    setTrace(base);

    void streamRun(
      BACKEND,
      task,
      {
        onStep: (s) => {
          collected.push(s);
          setTrace((t) => (t ? { ...t, steps: [...collected] } : t));
        },
        onDone: (final) => {
          setTrace((t) =>
            t
              ? {
                  ...t,
                  ...final,
                  steps: final.steps?.length ? final.steps : collected,
                }
              : t,
          );
          setLiveRunning(false);
        },
      },
      ac.signal,
    ).catch((err: Error) => {
      setLiveRunning(false);
      setTrace((t) =>
        t ? { ...t, status: "failed", report: `**Live run failed:** ${err.message}` } : t,
      );
    });
  }, []);

  const stopLive = useCallback(() => {
    abortRef.current?.abort();
    setLiveRunning(false);
  }, []);

  // ---- derive what the timeline / report should show ----------------------
  const liveView = isLive;
  const visibleCount = liveView ? steps.length : state.visibleCount;
  const activeIndex = liveView ? steps.length - 1 : state.activeIndex;

  const answerIdx = steps.findIndex((s) => s.type === "answer");
  const reportRevealed = liveView
    ? Boolean(trace?.report)
    : answerIdx >= 0
      ? visibleCount > answerIdx
      : visibleCount >= steps.length && steps.length > 0;

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <TopNav live={LIVE_ENABLED} />

      <div className="mx-auto grid max-w-[1280px] grid-cols-1 gap-5 px-5 py-5 lg:grid-cols-[280px_minmax(0,1fr)]">
        {/* sidebar */}
        <aside className="flex flex-col gap-3 lg:sticky lg:top-[72px] lg:h-[calc(100vh-92px)] lg:overflow-y-auto lg:pr-1">
          {LIVE_ENABLED ? (
            <LiveRunForm running={liveRunning} onSubmit={startLive} onStop={stopLive} />
          ) : null}
          {index ? (
            <RunList
              entries={index}
              selectedId={selectedSlug ? `run-${selectedSlug}` : null}
              onSelect={openTrace}
            />
          ) : (
            <RunListSkeleton />
          )}
          <EvalScorecard />
          <RecoveryLegend />
        </aside>

        {/* main */}
        <main className="flex min-w-0 flex-col gap-4">
          {loadError ? (
            <ErrorState message={loadError} />
          ) : traceLoading || !trace ? (
            <MainSkeleton />
          ) : (
            <>
              <RunHeader trace={trace} />

              {trace.economics ? <RunEconomics economics={trace.economics} /> : null}

              {liveView ? (
                <LiveStatusBar running={liveRunning} count={steps.length} />
              ) : (
                <ReplayControls state={state} controls={controls} />
              )}

              <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
                <section className="min-w-0">
                  {steps.length === 0 ? (
                    <EmptyTimeline running={liveRunning} />
                  ) : (
                    <Timeline
                      steps={steps}
                      visibleCount={visibleCount}
                      activeIndex={activeIndex}
                      autoScroll={!liveView ? state.status === "playing" : liveRunning}
                    />
                  )}
                </section>
                <section className="min-w-0 xl:sticky xl:top-[72px] xl:self-start">
                  <ReportView trace={trace} revealed={reportRevealed} />
                </section>
              </div>
            </>
          )}
          <Footer />
        </main>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //
function LiveStatusBar({ running, count }: { running: boolean; count: number }) {
  return (
    <div className="flex items-center gap-2 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5 text-[13px] shadow-[var(--shadow-1)]">
      <span
        className={`h-2 w-2 rounded-full ${running ? "status-pulse" : ""}`}
        style={{
          backgroundColor: running ? "var(--info)" : "var(--ok)",
          color: running ? "var(--info)" : "var(--ok)",
        }}
      />
      <span className="text-[var(--text-dim)]">
        {running ? "Agent is running live…" : "Live run complete."}
      </span>
      <span className="ml-auto font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)]">
        {count} steps
      </span>
    </div>
  );
}

function EmptyTimeline({ running }: { running: boolean }) {
  return (
    <div className="fade-in flex flex-col items-center justify-center gap-3 rounded-[var(--radius-card)] border border-dashed border-[var(--border)] bg-[var(--surface)] py-16 text-center">
      <span
        className={`flex h-10 w-10 items-center justify-center rounded-[10px] border border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)] ${
          running ? "pulse-ring" : ""
        }`}
      >
        {running ? (
          <Loader2 size={18} className="animate-spin text-[var(--info)]" />
        ) : (
          <Inbox size={18} />
        )}
      </span>
      <p className="text-[13px] text-[var(--text-dim)]">
        {running ? "Waiting for the first step…" : "No steps to show."}
      </p>
      {running ? (
        <p className="text-[11px] text-[var(--muted)]">
          The agent is thinking — steps will stream in as they happen.
        </p>
      ) : null}
    </div>
  );
}

function ErrorState({ message }: { message: string }) {
  return (
    <div className="fade-in flex flex-col items-center justify-center gap-3 rounded-[var(--radius-card)] border border-[var(--err)] bg-[color-mix(in_oklab,var(--err)_8%,var(--surface))] px-6 py-16 text-center">
      <span className="flex h-10 w-10 items-center justify-center rounded-[10px] bg-[color-mix(in_oklab,var(--err)_14%,transparent)] text-[var(--err)]">
        <AlertTriangle size={20} />
      </span>
      <p className="text-[14px] font-semibold text-[var(--text)]">Couldn’t load traces</p>
      <p className="max-w-sm font-[family-name:var(--font-mono)] text-[12px] text-[var(--text-dim)]">
        {message}
      </p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="focus-ring mt-1 inline-flex items-center gap-1.5 rounded-[var(--radius-ctrl)] border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-[12px] font-medium text-[var(--text-dim)] transition-colors duration-200 hover:border-[var(--border-strong)] hover:text-[var(--text)]"
      >
        <RotateCcw size={13} /> Retry
      </button>
    </div>
  );
}

function MainSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <div className="skeleton h-24 rounded-[var(--radius-card)]" />
      <div className="skeleton h-14 rounded-[var(--radius-card)]" />
      <div className="flex flex-col gap-3">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="skeleton h-20 rounded-[var(--radius-card)]" />
        ))}
      </div>
    </div>
  );
}

function RunListSkeleton() {
  return (
    <div className="flex flex-col gap-2">
      {[0, 1, 2].map((i) => (
        <div key={i} className="skeleton h-16 rounded-[var(--radius-ctrl)]" />
      ))}
    </div>
  );
}

function Footer() {
  return (
    <footer className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-4 text-[12px] text-[var(--muted)]">
      <span>
        Built by{" "}
        <span className="font-medium text-[var(--text-dim)]">Paul-Émile Chenal</span> · a
        from-scratch ReAct agent — no LangChain.
      </span>
      <span className="font-[family-name:var(--font-mono)] text-[11px]">
        thought → tool → observation → recovery → report
      </span>
    </footer>
  );
}
