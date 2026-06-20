"""Tests for the reflection / self-critique quality gate."""

import pytest

from agent.loop import AgentRunner
from agent.providers import LLMResponse, MockProvider, ProviderChain, ToolCall
from agent.recovery import RetryPolicy
from agent.reflection import HeuristicReflector, LLMReflector, ReflectionVerdict
from agent.schemas import RunStatus, StepType
from agent.tools import Tool

from .conftest import noop_sleep, tool_response


GOOD_REPORT = (
    "# Capital of France\n\n## Key findings\n"
    "Paris is the capital and most populous city of France, with about 2.1 "
    "million residents in the city proper. It has been the capital since the "
    "tenth century and is the country's political and economic centre.\n\n"
    "## Sources\n- web_search result on France's capital\n"
)
THIN_REPORT = "# France\nThe capital is Paris."


# --------------------------------------------------------------------------- #
# heuristic reflector
# --------------------------------------------------------------------------- #
def test_heuristic_passes_a_solid_report():
    obs = ["Paris is the capital and most populous city of France, ~2.1M residents."]
    v = HeuristicReflector().critique("What is the capital of France?", GOOD_REPORT, obs)
    assert v.ok
    assert all(v.checks.values())


def test_heuristic_flags_thin_report():
    v = HeuristicReflector().critique("capital of France?", THIN_REPORT, ["Paris is the capital."])
    assert not v.ok
    assert v.checks["long_enough"] is False
    assert v.checks["has_sources"] is False


def test_heuristic_flags_ungrounded_report():
    # report shares no vocabulary with the observations -> not grounded
    obs = ["The boiling point of water is 100 degrees Celsius at sea level."]
    report = (
        "# Stock Market\n\n## Findings\nThe equities rally continued as investors "
        "rotated into technology shares and bond yields fell across maturities.\n\n"
        "## Sources\n- analyst note\n"
    )
    v = HeuristicReflector().critique("water boiling point?", report, obs)
    assert not v.ok
    assert v.checks["grounded"] is False


def test_heuristic_no_observations_is_grounded_by_default():
    v = HeuristicReflector().critique("reason it out", GOOD_REPORT, [])
    assert v.checks["grounded"] is True


# --------------------------------------------------------------------------- #
# LLM reflector — JSON parse + graceful fallback
# --------------------------------------------------------------------------- #
class _JudgeProvider:
    def __init__(self, text):
        self._text = text

    def complete(self, system, messages, tools):
        return LLMResponse(text=self._text, stop_reason="end_turn")


def test_llm_reflector_parses_verdict():
    judge = _JudgeProvider('Sure: {"ok": false, "critique": "no sources cited"}')
    v = LLMReflector(judge).critique("t", "draft", ["obs"])
    assert v.ok is False
    assert "sources" in v.critique


def test_llm_reflector_falls_back_on_bad_json():
    judge = _JudgeProvider("the model rambled and produced no json at all")
    # falls back to the heuristic, which flags the thin draft
    v = LLMReflector(judge, fallback=HeuristicReflector()).critique("t", THIN_REPORT, ["Paris"])
    assert v.ok is False


# --------------------------------------------------------------------------- #
# end-to-end: a failed reflection drives one corrective revision
# --------------------------------------------------------------------------- #
def _report_tool(sink):
    def _w(title, markdown):
        sink["title"] = title
        sink["markdown"] = markdown
        return "saved"
    return Tool("write_report", "w",
                {"type": "object",
                 "properties": {"title": {"type": "string"}, "markdown": {"type": "string"}},
                 "required": ["title", "markdown"], "additionalProperties": False}, _w)


def test_reflection_triggers_one_corrective_pass():
    sink = {}
    script = [
        # first draft is thin -> reflection fails -> corrective pass
        tool_response("write_report", {"title": "France", "markdown": THIN_REPORT}),
        # revised draft is solid -> reflection passes -> finalize
        tool_response("write_report", {"title": "France", "markdown": GOOD_REPORT}),
    ]
    provider = MockProvider(script)
    chain = ProviderChain([provider], retry=RetryPolicy(retries=0), sleep=noop_sleep)
    runner = AgentRunner(chain, tools=[_report_tool(sink)], sleep=noop_sleep,
                         reflect=True, max_iterations=6,
                         tool_retry=RetryPolicy(retries=0, base_delay=0.0))
    run = runner.run("What is the capital of France?")

    # the gate fires once (bounded to a single corrective pass); the failed
    # critique sends the draft back, the revised report then finalizes.
    reflections = [s for s in run.steps if s.type == StepType.REFLECTION]
    assert len(reflections) == 1
    assert reflections[0].recovery["passed"] is False
    assert run.status == RunStatus.COMPLETED
    assert "most populous" in run.report  # the revised report shipped
    assert run.stats["reflections"] == 1


def test_reflection_is_bounded_to_one_corrective_pass():
    # the model keeps shipping thin reports; the gate fires only once, then the
    # second thin report is accepted (single corrective pass), so the run still
    # terminates rather than looping.
    sink = {}
    script = [
        tool_response("write_report", {"title": "T", "markdown": THIN_REPORT}),
        tool_response("write_report", {"title": "T", "markdown": THIN_REPORT}),
    ]
    provider = MockProvider(script)
    chain = ProviderChain([provider], retry=RetryPolicy(retries=0), sleep=noop_sleep)
    runner = AgentRunner(chain, tools=[_report_tool(sink)], sleep=noop_sleep,
                         reflect=True, max_iterations=6,
                         tool_retry=RetryPolicy(retries=0, base_delay=0.0))
    run = runner.run("q")
    assert run.status == RunStatus.COMPLETED
    assert run.stats["reflections"] == 1  # only the first draft was gated
