"""LLM-as-judge (G-Eval style) for the final report — live/nightly only.

Offline CI uses the deterministic rubric in scorers.py so it stays free and
reproducible. When an ANTHROPIC_API_KEY is present, this judge grades the report
on three axes (groundedness, completeness, citation quality) with a cheap model
(claude-haiku-4-5 by default), returning calibrated 0..1 scores.

It degrades safely: any API or parse error yields a neutral, clearly-labelled
result rather than crashing the harness.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Optional

from agent.providers import AnthropicProvider

JUDGE_SYSTEM = (
    "You are a meticulous evaluator of research reports. Score the REPORT against "
    "the TASK and the agent's gathered OBSERVATIONS on three axes, each an integer "
    "0-5:\n"
    "  groundedness  — are claims supported by the observations (not invented)?\n"
    "  completeness  — does it fully answer the task?\n"
    "  citations     — are sources present and credible?\n"
    "Respond with ONLY JSON: "
    '{"groundedness": int, "completeness": int, "citations": int, "rationale": "..."}'
)


@dataclass
class JudgeResult:
    groundedness: float
    completeness: float
    citations: float
    rationale: str
    available: bool = True

    @property
    def aggregate(self) -> float:
        return round((self.groundedness + self.completeness + self.citations) / 3, 3)

    def to_dict(self) -> dict[str, Any]:
        return {
            "groundedness": self.groundedness,
            "completeness": self.completeness,
            "citations": self.citations,
            "aggregate": self.aggregate,
            "rationale": self.rationale,
            "available": self.available,
        }


def _neutral(msg: str) -> JudgeResult:
    return JudgeResult(0.0, 0.0, 0.0, msg, available=False)


def judge_report(
    task: str,
    report: str,
    observations: list[str],
    *,
    model: str = "claude-haiku-4-5",
    provider: Optional[Any] = None,
) -> JudgeResult:
    """Grade a report with an LLM judge. Returns an unavailable result if no key."""
    provider = provider or AnthropicProvider(model)
    obs = "\n---\n".join(observations[:8])[:8000] or "(none)"
    user = f"TASK:\n{task}\n\nOBSERVATIONS:\n{obs}\n\nREPORT:\n{report}"
    try:
        resp = provider.complete(JUDGE_SYSTEM, [{"role": "user", "content": user}], [])
    except Exception as exc:  # no key / network / rate-limit
        return _neutral(f"judge unavailable: {type(exc).__name__}: {exc}")
    try:
        m = re.search(r"\{.*\}", resp.text, re.S)
        payload = json.loads(m.group(0)) if m else {}
        return JudgeResult(
            groundedness=round(float(payload.get("groundedness", 0)) / 5, 3),
            completeness=round(float(payload.get("completeness", 0)) / 5, 3),
            citations=round(float(payload.get("citations", 0)) / 5, 3),
            rationale=str(payload.get("rationale", "")).strip(),
        )
    except Exception as exc:
        return _neutral(f"judge parse failed: {type(exc).__name__}: {exc}")
