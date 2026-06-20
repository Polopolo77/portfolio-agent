"""Scorers — turn a completed :class:`Run` + its golden spec into numeric scores.

Two families, mirroring how agents are actually evaluated in 2026:

  * Trajectory scorers (deterministic, offline): grade the *path* the agent took
    using the Step trace it already emits — did it call the right tools, was it
    efficient, were its arguments valid, did it call write_report exactly once.
  * Destination scorers: grade the *final report* — required sources/keywords
    present, well-structured. A G-Eval-style LLM judge is available separately
    (judge.py) for groundedness/completeness on live runs; offline we use the
    deterministic rubric so CI stays free and reproducible.

Every scorer returns a :class:`Score` in [0, 1] with a short rationale, so the
scorecard can show per-scorer pass/fail and a weighted aggregate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Score:
    name: str
    value: float                       # 0.0 .. 1.0
    passed: bool
    detail: str = ""
    weight: float = 1.0


@dataclass
class GoldenTask:
    """One row of the golden dataset."""

    id: str
    task: str
    expected_tools: list[str] = field(default_factory=list)   # tools that SHOULD be used (subset)
    forbidden_tools: list[str] = field(default_factory=list)
    ideal_iterations: int = 3                                   # for step-efficiency
    expected_status: str = "completed"
    required_keywords: list[str] = field(default_factory=list)  # must appear in the report
    required_sources: int = 1                                   # min entries under Sources
    rubric: str = ""                                            # free-text, for the LLM judge

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "GoldenTask":
        return cls(
            id=d["id"], task=d["task"],
            expected_tools=d.get("expected_tools", []),
            forbidden_tools=d.get("forbidden_tools", []),
            ideal_iterations=d.get("ideal_iterations", 3),
            expected_status=d.get("expected_status", "completed"),
            required_keywords=d.get("required_keywords", []),
            required_sources=d.get("required_sources", 1),
            rubric=d.get("rubric", ""),
        )


# --------------------------------------------------------------------------- #
# helpers over the serialised run dict
# --------------------------------------------------------------------------- #
def _tools_used(run: dict) -> list[str]:
    return [s.get("tool") for s in run["steps"]
            if s.get("type") == "tool_call" and s.get("tool")]


def _iterations(run: dict) -> int:
    return int(run.get("stats", {}).get("iterations", 0)) or 1


# --------------------------------------------------------------------------- #
# trajectory scorers
# --------------------------------------------------------------------------- #
def score_tool_correctness(run: dict, gold: GoldenTask) -> Score:
    used = set(_tools_used(run))
    expected = set(gold.expected_tools)
    forbidden = set(gold.forbidden_tools)
    missing = expected - used
    used_forbidden = used & forbidden
    ok = not missing and not used_forbidden
    if not expected and not forbidden:
        return Score("tool_correctness", 1.0, True, "no tool expectations")
    # partial credit for expected coverage, zeroed if a forbidden tool was used
    coverage = (len(expected & used) / len(expected)) if expected else 1.0
    value = 0.0 if used_forbidden else coverage
    detail = []
    if missing:
        detail.append(f"missing {sorted(missing)}")
    if used_forbidden:
        detail.append(f"used forbidden {sorted(used_forbidden)}")
    return Score("tool_correctness", round(value, 3), ok, "; ".join(detail) or "all expected tools used")


def score_step_efficiency(run: dict, gold: GoldenTask) -> Score:
    used = _iterations(run)
    ideal = max(1, gold.ideal_iterations)
    # 1.0 if at or under ideal; decays as it overshoots; never below 0
    value = 1.0 if used <= ideal else max(0.0, 1.0 - (used - ideal) / (ideal * 2))
    passed = value >= 0.5
    return Score("step_efficiency", round(value, 3), passed,
                 f"{used} iterations vs ideal {ideal}")


def score_write_report_once(run: dict, gold: GoldenTask) -> Score:
    calls = [s for s in run["steps"]
             if s.get("type") == "tool_call" and s.get("tool") == "write_report"]
    n = len(calls)
    # for tasks expected to complete, exactly one report is correct; for tasks
    # expected to escalate (needs_review), zero is correct.
    expected_n = 1 if gold.expected_status == "completed" else 0
    ok = n == expected_n
    return Score("write_report_once", 1.0 if ok else 0.0, ok,
                 f"write_report called {n}x (expected {expected_n})")


def score_argument_validity(run: dict, gold: GoldenTask) -> Score:
    # the loop emits a 'validator' recovery when args fail their schema
    validator_hits = sum(
        1 for s in run["steps"]
        if isinstance(s.get("recovery"), dict)
        and s["recovery"].get("layer") == "validator"
    )
    tool_calls = max(1, len(_tools_used(run)))
    value = max(0.0, 1.0 - validator_hits / tool_calls)
    passed = validator_hits == 0
    return Score("argument_validity", round(value, 3), passed,
                 f"{validator_hits} schema-invalid tool call(s)")


def score_status(run: dict, gold: GoldenTask) -> Score:
    ok = run.get("status") == gold.expected_status
    return Score("status_match", 1.0 if ok else 0.0, ok,
                 f"status={run.get('status')} (expected {gold.expected_status})")


# --------------------------------------------------------------------------- #
# destination scorers (deterministic rubric)
# --------------------------------------------------------------------------- #
def _sources_count(report: str) -> int:
    lower = report.lower()
    m = re.search(r"(?:^|\n)#+\s*sources?\b", lower)
    if not m:
        return 0
    tail = report[m.end():]
    return len([ln for ln in tail.splitlines() if ln.strip().startswith(("-", "*", "1", "2", "3"))])


def score_citation_presence(run: dict, gold: GoldenTask) -> Score:
    if gold.expected_status != "completed":
        return Score("citation_presence", 1.0, True, "n/a (escalated run)")
    n = _sources_count(run.get("report", ""))
    ok = n >= gold.required_sources
    value = min(1.0, n / max(1, gold.required_sources))
    return Score("citation_presence", round(value, 3), ok,
                 f"{n} source(s) (need {gold.required_sources})")


def score_completeness(run: dict, gold: GoldenTask) -> Score:
    if gold.expected_status != "completed" or not gold.required_keywords:
        return Score("completeness", 1.0, True, "no keyword rubric")
    report = run.get("report", "").lower()
    hits = [k for k in gold.required_keywords if k.lower() in report]
    value = len(hits) / len(gold.required_keywords)
    ok = value >= 0.7
    missing = [k for k in gold.required_keywords if k.lower() not in report]
    return Score("completeness", round(value, 3), ok,
                 f"{len(hits)}/{len(gold.required_keywords)} key points"
                 + (f"; missing {missing}" if missing else ""))


# --------------------------------------------------------------------------- #
# aggregation
# --------------------------------------------------------------------------- #
TRAJECTORY_SCORERS = [
    score_tool_correctness, score_step_efficiency, score_write_report_once,
    score_argument_validity, score_status,
]
DESTINATION_SCORERS = [score_citation_presence, score_completeness]


def score_run(run: dict, gold: GoldenTask) -> dict[str, Any]:
    """Run every scorer; return per-scorer scores + a weighted aggregate."""
    scores = [s(run, gold) for s in TRAJECTORY_SCORERS + DESTINATION_SCORERS]
    total_w = sum(s.weight for s in scores) or 1.0
    aggregate = sum(s.value * s.weight for s in scores) / total_w
    return {
        "task_id": gold.id,
        "task": gold.task,
        "status": run.get("status"),
        "aggregate": round(aggregate, 3),
        "passed": all(s.passed for s in scores),
        "scores": [s.__dict__ for s in scores],
        "economics": run.get("economics", {}),
    }
