"""Self-critique / reflection — a quality gate before a report is finalized.

An agent can reach a *plausible-looking* answer via a weak path (no sources,
thin coverage, internal contradictions). Reflection adds one verification pass:
the draft report is critiqued against the task and the agent's own gathered
observations, and if it fails, the loop runs one corrective iteration instead of
shipping it.

Two reflectors are provided:

    HeuristicReflector  deterministic, zero-cost, offline — used in tests and in
                        the committed traces. Checks structure, sourcing,
                        grounding overlap with observations, and length.
    LLMReflector        model-graded (e.g. claude-haiku-4-5 as a cheap judge) for
                        live runs. Falls back to the heuristic if the judge call
                        or its JSON parse fails, so reflection never breaks a run.

Both return a :class:`ReflectionVerdict`. The gate is bounded to a single
corrective pass per run by the loop, so it can never spin forever.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol


@dataclass
class ReflectionVerdict:
    ok: bool
    critique: str = ""
    checks: dict[str, bool] = field(default_factory=dict)


class Reflector(Protocol):
    def critique(self, task: str, draft: str, observations: list[str]) -> ReflectionVerdict:
        ...


# --------------------------------------------------------------------------- #
# Heuristic (deterministic, offline)
# --------------------------------------------------------------------------- #
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is",
    "are", "was", "were", "be", "by", "as", "at", "from", "that", "this", "it",
    "how", "what", "when", "which", "their", "they", "its", "into", "over",
}


def _keywords(text: str) -> set[str]:
    return {
        w for w in re.findall(r"[a-zA-Z][a-zA-Z0-9_\-]{2,}", text.lower())
        if w not in _STOPWORDS
    }


class HeuristicReflector:
    """Cheap, deterministic report critique used offline and in tests."""

    def __init__(self, min_words: int = 40):
        self.min_words = min_words

    def critique(self, task: str, draft: str, observations: list[str]) -> ReflectionVerdict:
        draft = draft or ""
        words = len(draft.split())
        lower = draft.lower()

        has_sources = bool(re.search(r"(^|\n)#+\s*sources?\b", lower)) or "source" in lower
        has_heading = "#" in draft
        long_enough = words >= self.min_words

        # grounding: does the report share substantive vocabulary with what the
        # agent actually observed? (guards against ungrounded, invented reports)
        obs_kw = set()
        for o in observations:
            obs_kw |= _keywords(o)
        draft_kw = _keywords(draft)
        if obs_kw:
            overlap = len(draft_kw & obs_kw) / max(1, len(draft_kw))
            grounded = overlap >= 0.10
        else:
            grounded = True  # no observations to ground against (e.g. pure reasoning)

        checks = {
            "has_sources": has_sources,
            "has_heading": has_heading,
            "long_enough": long_enough,
            "grounded": grounded,
        }
        failed = [k for k, v in checks.items() if not v]
        if not failed:
            return ReflectionVerdict(True, "Draft passes structure, sourcing and grounding checks.", checks)

        reasons = {
            "has_sources": "missing a Sources section",
            "has_heading": "missing Markdown headings/structure",
            "long_enough": f"too short (<{self.min_words} words) for a research report",
            "grounded": "claims are not well grounded in the gathered observations",
        }
        critique = "; ".join(reasons[k] for k in failed) + "."
        return ReflectionVerdict(False, critique, checks)


# --------------------------------------------------------------------------- #
# LLM-graded (live runs) — wraps a provider and falls back to the heuristic
# --------------------------------------------------------------------------- #
_JUDGE_PROMPT = (
    "You are a strict research-report reviewer. Given the user's TASK, the draft "
    "REPORT, and the raw OBSERVATIONS the agent gathered, decide if the report is "
    "good enough to ship. Check: (1) every key claim is grounded in the "
    "observations, (2) it has a Sources section, (3) it actually answers the task, "
    "(4) no internal contradictions. Reply with ONLY a JSON object: "
    '{"ok": true|false, "critique": "<one or two sentences>"}.'
)


class LLMReflector:
    """Model-graded reflector for live runs (cheap judge model)."""

    def __init__(self, provider: Any, fallback: Optional[Reflector] = None):
        self.provider = provider
        self.fallback = fallback or HeuristicReflector()

    def critique(self, task: str, draft: str, observations: list[str]) -> ReflectionVerdict:
        obs = "\n---\n".join(observations[:6]) or "(none)"
        user = (f"TASK:\n{task}\n\nREPORT:\n{draft}\n\n"
                f"OBSERVATIONS:\n{obs[:6000]}")
        try:
            resp = self.provider.complete(
                _JUDGE_PROMPT, [{"role": "user", "content": user}], [])
            payload = _extract_json(resp.text)
            ok = bool(payload.get("ok", True))
            critique = str(payload.get("critique", "")).strip() or (
                "Judge approved." if ok else "Judge flagged issues.")
            return ReflectionVerdict(ok, critique, {"judge": ok})
        except Exception:
            # never let the judge break a run — degrade to the heuristic
            return self.fallback.critique(task, draft, observations)


def _extract_json(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in judge reply")
    return json.loads(m.group(0))
