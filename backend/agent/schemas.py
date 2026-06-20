"""Trace data model — the single source of truth shared by the backend,
the SQLite store and the JSON the Next.js dashboard replays."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Optional


class StepType(str, Enum):
    """The kinds of events that make up an agent trace."""

    THOUGHT = "thought"          # the model's reasoning before acting
    TOOL_CALL = "tool_call"      # a tool invocation with typed input
    OBSERVATION = "observation"  # the tool's result fed back to the model
    RECOVERY = "recovery"        # a recovery layer kicked in
    SECURITY = "security"        # Layer 0 guard sanitised untrusted content
    REFLECTION = "reflection"    # model self-critique before finalizing
    ANSWER = "answer"            # the final synthesized answer / report


class RunStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    NEEDS_REVIEW = "needs_review"  # human-in-the-loop escape hatch (layer 5)
    FAILED = "failed"


def _now_iso() -> str:
    # time.gmtime avoids importing datetime just for an ISO stamp
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class Step:
    """One event in a run's timeline. `offset_ms` is milliseconds since the
    run started, so the dashboard can replay with realistic pacing."""

    index: int
    type: StepType
    offset_ms: int = 0
    title: str = ""
    content: str = ""
    # tool_call / observation
    tool: Optional[str] = None
    tool_input: Optional[dict[str, Any]] = None
    tool_output: Optional[str] = None
    duration_ms: Optional[int] = None
    # recovery
    recovery: Optional[dict[str, Any]] = None  # {layer, attempt, detail}
    # bookkeeping
    tokens: Optional[dict[str, int]] = None
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["type"] = self.type.value
        return {k: v for k, v in d.items() if v is not None or k in ("content",)}


@dataclass
class Run:
    """A full agent run — the unit the dashboard replays."""

    task: str
    model: str
    id: str = field(default_factory=lambda: new_id("run"))
    status: RunStatus = RunStatus.RUNNING
    created_at: str = field(default_factory=_now_iso)
    duration_ms: int = 0
    steps: list[Step] = field(default_factory=list)
    report: str = ""
    tokens: dict[str, int] = field(default_factory=lambda: {"input": 0, "output": 0})
    stats: dict[str, int] = field(default_factory=dict)
    # provenance for the dashboard header chips
    providers_used: list[str] = field(default_factory=list)
    # tokens actually attributed to each provider that answered (so a Layer-2
    # fallback shows a real split instead of crediting the lead chain everything)
    tokens_by_provider: dict[str, dict[str, int]] = field(default_factory=dict)
    # derived $/latency/token aggregates (filled by finalize())
    economics: dict[str, Any] = field(default_factory=dict)
    _start: float = field(default_factory=time.monotonic, repr=False)

    # -- mutation helpers -------------------------------------------------
    def add(self, step: Step) -> Step:
        step.index = len(self.steps)
        if step.offset_ms == 0:
            step.offset_ms = int((time.monotonic() - self._start) * 1000)
        self.steps.append(step)
        return step

    def finalize(self, status: RunStatus, report: str = "") -> None:
        self.status = status
        if report:
            self.report = report
        self.duration_ms = int((time.monotonic() - self._start) * 1000)
        self.stats = {
            "steps": len(self.steps),
            "tool_calls": sum(1 for s in self.steps if s.type == StepType.TOOL_CALL),
            "recoveries": sum(1 for s in self.steps
                              if s.type in (StepType.RECOVERY, StepType.SECURITY)),
            "reflections": sum(1 for s in self.steps if s.type == StepType.REFLECTION),
            "iterations": max((s.tokens or {}).get("iteration", 0) for s in self.steps) if self.steps else 0,
        }
        # derived economics (cost / latency / token split / recovery-by-layer)
        from .economics import compute_economics

        self.economics = compute_economics(
            model=self.model,
            tokens=self.tokens,
            steps=[s.to_dict() for s in self.steps],
            providers_used=self.providers_used,
            tokens_by_provider=self.tokens_by_provider,
        )

    # -- serialisation ----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "task": self.task,
            "model": self.model,
            "status": self.status.value,
            "createdAt": self.created_at,
            "durationMs": self.duration_ms,
            "tokens": self.tokens,
            "stats": self.stats,
            "providersUsed": self.providers_used,
            "economics": self.economics,
            "report": self.report,
            "steps": [s.to_dict() for s in self.steps],
        }
