"use client";

import {
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  FastForward,
} from "lucide-react";
import type { ReplayControls as Controls, ReplayState } from "@/lib/useReplay";
import { formatClock } from "@/lib/format";

const SPEEDS = [1, 2, 4];

export function ReplayControls({
  state,
  controls,
}: {
  state: ReplayState;
  controls: Controls;
}) {
  const playing = state.status === "playing";

  return (
    <div className="flex flex-col gap-2.5 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-3 shadow-[var(--shadow-1)]">
      {/* scrubber */}
      <div className="flex items-center gap-3">
        <span className="w-10 text-right font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)] tabular-nums">
          {formatClock(state.virtualTime)}
        </span>
        <input
          type="range"
          min={0}
          max={state.endTime}
          value={state.virtualTime}
          onChange={(e) => controls.seek(Number(e.target.value))}
          aria-label="Scrub replay"
          className="replay-range h-1 flex-1 cursor-pointer appearance-none rounded-full"
          style={{
            background: `linear-gradient(to right, var(--accent) ${
              state.progress * 100
            }%, var(--border-strong) ${state.progress * 100}%)`,
          }}
        />
        <span className="w-10 font-[family-name:var(--font-mono)] text-[11px] text-[var(--muted)] tabular-nums">
          {formatClock(state.endTime)}
        </span>
      </div>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1">
          <CtrlButton label="Restart" onClick={controls.restart}>
            <RotateCcw size={15} />
          </CtrlButton>
          <CtrlButton label="Previous step" onClick={controls.stepBack}>
            <SkipBack size={15} />
          </CtrlButton>
          <button
            onClick={controls.toggle}
            aria-label={playing ? "Pause" : "Play"}
            className="focus-ring flex h-9 w-9 items-center justify-center rounded-full bg-[var(--accent)] text-[var(--on-accent)] shadow-[var(--shadow-1)] transition-colors duration-200 hover:bg-[var(--accent-hover)]"
          >
            {playing ? <Pause size={16} /> : <Play size={16} className="ml-0.5" />}
          </button>
          <CtrlButton label="Next step" onClick={controls.stepForward}>
            <SkipForward size={15} />
          </CtrlButton>
          <CtrlButton label="Reveal all" onClick={controls.revealAll}>
            <FastForward size={15} />
          </CtrlButton>
        </div>

        <div className="flex items-center gap-1 rounded-[var(--radius-ctrl)] border border-[var(--border)] p-0.5">
          {SPEEDS.map((s) => (
            <button
              key={s}
              onClick={() => controls.setSpeed(s)}
              className={`focus-ring rounded-[6px] px-2 py-1 font-[family-name:var(--font-mono)] text-[11px] font-medium transition ${
                state.speed === s
                  ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "text-[var(--muted)] hover:text-[var(--text)]"
              }`}
            >
              {s}×
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

function CtrlButton({
  children,
  label,
  onClick,
}: {
  children: React.ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-label={label}
      title={label}
      className="focus-ring flex h-8 w-8 items-center justify-center rounded-[var(--radius-ctrl)] text-[var(--text-dim)] transition hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
    >
      {children}
    </button>
  );
}
