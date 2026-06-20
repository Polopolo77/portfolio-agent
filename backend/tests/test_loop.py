"""Tests for the hand-coded ReAct loop control flow (with a mock LLM)."""

import pytest

from agent.loop import AgentRunner
from agent.memory import Memory
from agent.providers import LLMResponse, MockProvider, ProviderChain, ToolCall
from agent.recovery import RetryPolicy
from agent.schemas import RunStatus, StepType
from agent.tools import Tool
from tests.conftest import noop_sleep, text_response, tool_response


def make_runner(script, tools=None, memory=None, fail_times=0, **kw):
    provider = MockProvider(script, fail_times=fail_times)
    chain = ProviderChain([provider], retry=RetryPolicy(retries=1, base_delay=0.0, jitter=0.0),
                          sleep=noop_sleep)
    # these tests exercise control flow, not the reflection quality gate; the
    # gate has its own tests in test_reflection.py. Default it off here so a
    # short scripted report finalizes directly.
    kw.setdefault("reflect", False)
    runner = AgentRunner(chain, tools=tools, memory=memory,
                         tool_retry=RetryPolicy(retries=2, base_delay=0.0, jitter=0.0),
                         sleep=noop_sleep, **kw)
    return runner


def echo_tool(output="ok", name="web_search"):
    return Tool(
        name=name,
        description="test tool",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}},
                      "required": ["query"], "additionalProperties": False},
        func=lambda **kw: output,
    )


def report_tool(sink):
    def _write(title, markdown):
        sink["title"] = title
        sink["markdown"] = markdown
        return "saved"

    return Tool(
        name="write_report",
        description="write report",
        input_schema={"type": "object",
                      "properties": {"title": {"type": "string"}, "markdown": {"type": "string"}},
                      "required": ["title", "markdown"], "additionalProperties": False},
        func=_write,
    )


# --------------------------------------------------------------------------- #
def test_direct_answer_without_tools():
    runner = make_runner([text_response("The answer is 42.")], tools=[echo_tool()])
    run = runner.run("What is the answer?")
    assert run.status == RunStatus.COMPLETED
    assert "42" in run.report
    types = [s.type for s in run.steps]
    assert StepType.THOUGHT in types
    assert StepType.ANSWER in types
    assert run.stats["tool_calls"] == 0


def test_single_tool_then_report():
    sink = {}
    tools = [echo_tool(output="Paris is the capital of France."), report_tool(sink)]
    script = [
        tool_response("web_search", {"query": "capital of France"}, text="Let me search."),
        tool_response("write_report",
                      {"title": "France", "markdown": "# France\nThe capital is **Paris**."},
                      text="I have enough to write the report."),
    ]
    runner = make_runner(script, tools=tools)
    run = runner.run("What is the capital of France?")

    assert run.status == RunStatus.COMPLETED
    assert "Paris" in run.report
    assert sink["title"] == "France"
    # control flow: thought -> tool_call -> observation -> thought -> tool_call -> answer
    seq = [s.type for s in run.steps]
    assert seq.count(StepType.TOOL_CALL) == 2
    assert seq.count(StepType.OBSERVATION) == 2
    assert seq[-1] == StepType.ANSWER
    assert run.stats["tool_calls"] == 2


def test_validation_failure_triggers_validator_recovery():
    # model omits the required 'query' arg -> Layer 4 validator fires, no tool run
    tool_ran = {"n": 0}
    tool = Tool(
        name="web_search", description="t",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}},
                      "required": ["query"], "additionalProperties": False},
        func=lambda **kw: tool_ran.__setitem__("n", tool_ran["n"] + 1) or "ran",
    )
    script = [
        tool_response("web_search", {}, text="searching"),          # invalid (missing query)
        text_response("I'll stop and answer directly: 7."),          # then answers
    ]
    runner = make_runner(script, tools=[tool])
    run = runner.run("q")

    recoveries = [s for s in run.steps if s.type == StepType.RECOVERY]
    assert any(r.recovery and r.recovery.get("layer") == "validator" for r in recoveries)
    assert tool_ran["n"] == 0  # tool never executed with bad args
    assert run.status == RunStatus.COMPLETED


def test_tool_failure_opens_circuit_breaker():
    # a tool that always throws; breaker threshold 2 with 2 retries each
    fail_tool = Tool(
        name="web_search", description="t",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}},
                      "required": ["query"], "additionalProperties": False},
        func=lambda **kw: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    # call the failing tool three times across iterations, then answer
    script = [
        tool_response("web_search", {"query": "a"}, call_id="c1"),
        tool_response("web_search", {"query": "b"}, call_id="c2"),
        tool_response("web_search", {"query": "c"}, call_id="c3"),
        text_response("Giving up on search; final answer."),
    ]
    runner = make_runner(script, tools=[fail_tool], circuit_threshold=2, circuit_cooldown=999)
    run = runner.run("q")

    breaker_events = [s for s in run.steps
                      if s.type == StepType.RECOVERY and s.recovery
                      and s.recovery.get("layer") == "circuit_breaker"]
    assert breaker_events, "expected the circuit breaker to open after repeated tool failures"
    assert run.status == RunStatus.COMPLETED


def test_max_iterations_escalates_to_human_review():
    # model loops forever calling a tool, never writes a report
    looping = [tool_response("web_search", {"query": f"q{i}"}, call_id=f"c{i}") for i in range(20)]
    runner = make_runner(looping, tools=[echo_tool(output="more data")], max_iterations=3)
    run = runner.run("endless task")
    assert run.status == RunStatus.NEEDS_REVIEW
    esc = [s for s in run.steps if s.type == StepType.RECOVERY
           and s.recovery and s.recovery.get("layer") == "human_in_the_loop"]
    assert esc, "expected a human-in-the-loop escalation step"


def test_steps_persisted_to_memory(tmp_path):
    db = str(tmp_path / "mem.db")
    mem = Memory(db)
    sink = {}
    tools = [echo_tool(output="data"), report_tool(sink)]
    script = [
        tool_response("web_search", {"query": "x"}),
        tool_response("write_report", {"title": "T", "markdown": "# T\nbody"}),
    ]
    runner = make_runner(script, tools=tools, memory=mem)
    run = runner.run("persist me")

    stored = mem.get_run(run.id)
    assert stored is not None
    assert stored["status"] == "completed"
    assert len(stored["steps"]) == len(run.steps)
    assert mem.list_runs()[0]["id"] == run.id
    mem.close()


def test_unknown_tool_is_handled_gracefully():
    script = [
        tool_response("nonexistent_tool", {"x": 1}),
        text_response("recovered, answering now."),
    ]
    runner = make_runner(script, tools=[echo_tool()])
    run = runner.run("q")
    obs = [s for s in run.steps if s.type == StepType.OBSERVATION]
    assert any("unknown tool" in (s.tool_output or "") for s in obs)
    assert run.status == RunStatus.COMPLETED
