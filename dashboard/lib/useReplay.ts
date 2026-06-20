"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Step } from "./types";

export type ReplayStatus = "idle" | "playing" | "paused" | "done";
const TICK_MS = 50;

export interface ReplayState {
  status: ReplayStatus;
  virtualTime: number;
  speed: number;
  visibleCount: number;
  activeIndex: number;
  endTime: number;
  progress: number; // 0..1
}

export interface ReplayControls {
  play: () => void;
  pause: () => void;
  toggle: () => void;
  restart: () => void;
  stepForward: () => void;
  stepBack: () => void;
  seek: (ms: number) => void;
  setSpeed: (s: number) => void;
  revealAll: () => void;
}

function stepEnd(step: Step): number {
  return step.offset_ms + (step.duration_ms ?? 700);
}

export function useReplay(steps: Step[]): {
  state: ReplayState;
  controls: ReplayControls;
} {
  const endTime = useMemo(
    () => (steps.length ? Math.max(...steps.map(stepEnd)) + 400 : 0),
    [steps],
  );

  const [status, setStatus] = useState<ReplayStatus>("idle");
  const [virtualTime, setVirtualTime] = useState(0);
  const [speed, setSpeedState] = useState(1);
  const raf = useRef<ReturnType<typeof setInterval> | null>(null);

  // restart playback whenever the trace (its step set) changes
  useEffect(() => {
    setStatus("idle");
    setVirtualTime(0);
  }, [steps]);

  const clear = useCallback(() => {
    if (raf.current) {
      clearInterval(raf.current);
      raf.current = null;
    }
  }, []);

  useEffect(() => {
    if (status !== "playing") {
      clear();
      return;
    }
    raf.current = setInterval(() => {
      setVirtualTime((t) => {
        const next = t + TICK_MS * speed;
        if (next >= endTime) {
          setStatus("done");
          return endTime;
        }
        return next;
      });
    }, TICK_MS);
    return clear;
  }, [status, speed, endTime, clear]);

  const visibleCount = useMemo(() => {
    let n = 0;
    for (const s of steps) if (s.offset_ms <= virtualTime) n++;
    return n;
  }, [steps, virtualTime]);

  const play = useCallback(() => {
    setStatus((prev) => {
      if (prev === "done") setVirtualTime(0);
      return "playing";
    });
  }, []);
  const pause = useCallback(() => setStatus("paused"), []);
  const toggle = useCallback(
    () => setStatus((p) => (p === "playing" ? "paused" : "playing")),
    [],
  );
  const restart = useCallback(() => {
    setVirtualTime(0);
    setStatus("playing");
  }, []);
  const seek = useCallback(
    (ms: number) => {
      setVirtualTime(Math.max(0, Math.min(ms, endTime)));
      setStatus((p) => (p === "playing" ? "playing" : "paused"));
    },
    [endTime],
  );
  const stepForward = useCallback(() => {
    setStatus("paused");
    setVirtualTime((t) => {
      const nextStep = steps.find((s) => s.offset_ms > t);
      return nextStep ? nextStep.offset_ms : endTime;
    });
  }, [steps, endTime]);
  const stepBack = useCallback(() => {
    setStatus("paused");
    setVirtualTime((t) => {
      const prev = [...steps].reverse().find((s) => s.offset_ms < t);
      return prev ? prev.offset_ms : 0;
    });
  }, [steps]);
  const revealAll = useCallback(() => {
    setVirtualTime(endTime);
    setStatus("done");
  }, [endTime]);
  const setSpeed = useCallback((s: number) => setSpeedState(s), []);

  return {
    state: {
      status,
      virtualTime,
      speed,
      visibleCount,
      activeIndex: visibleCount - 1,
      endTime,
      progress: endTime ? Math.min(1, virtualTime / endTime) : 0,
    },
    controls: {
      play,
      pause,
      toggle,
      restart,
      stepForward,
      stepBack,
      seek,
      setSpeed,
      revealAll,
    },
  };
}
