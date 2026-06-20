"use client";

import { useEffect, useRef } from "react";
import type { Step } from "@/lib/types";
import { StepCard } from "./StepCard";

export function Timeline({
  steps,
  visibleCount,
  activeIndex,
  autoScroll,
}: {
  steps: Step[];
  visibleCount: number;
  activeIndex: number;
  autoScroll: boolean;
}) {
  const activeRef = useRef<HTMLLIElement | null>(null);

  useEffect(() => {
    if (autoScroll && activeRef.current) {
      activeRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [activeIndex, autoScroll]);

  return (
    <div className="relative">
      {/* vertical rail */}
      <span
        aria-hidden
        className="absolute bottom-2 left-[23px] top-2 w-px bg-[var(--border)]"
      />
      <ol className="flex flex-col gap-3">
        {steps.map((step, i) => {
          const shown = i < visibleCount;
          if (!shown) {
            return (
              <li key={i} className="relative pl-12">
                <span className="absolute left-[18px] top-2 h-2.5 w-2.5 rounded-full border border-[var(--border)] bg-[var(--bg)]" />
                <div className="h-12 rounded-[var(--radius-card)] border border-dashed border-[var(--border)] opacity-30" />
              </li>
            );
          }
          return (
            <li key={i} ref={i === activeIndex ? activeRef : null}>
              <StepCard step={step} active={i === activeIndex} dimmed={false} />
            </li>
          );
        })}
      </ol>
    </div>
  );
}
