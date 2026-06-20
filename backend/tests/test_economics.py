"""Tests for run economics — cost, latency percentiles, recovery-by-layer."""

import pytest

from agent.economics import compute_economics, cost_usd
from agent.loop import AgentRunner
from agent.providers import LLMResponse, MockProvider, ProviderChain, ToolCall
from agent.recovery import RetryPolicy

from .conftest import noop_sleep


def test_cost_usd_uses_price_table():
    # sonnet: $3/$15 per Mtok -> 1M in + 1M out = $18
    assert cost_usd("claude-sonnet-4-6", 1_000_000, 1_000_000) == pytest.approx(18.0)
    # haiku is cheaper
    assert cost_usd("claude-haiku-4-5", 1_000_000, 0) == pytest.approx(1.0)
    # mock is free
    assert cost_usd("mock-model", 5000, 5000) == 0.0


def test_cost_usd_unknown_model_falls_back_not_zero():
    assert cost_usd("some-future-model", 1_000_000, 0) > 0


def test_compute_economics_latency_percentiles_and_layers():
    steps = [
        {"type": "observation", "duration_ms": 100},
        {"type": "observation", "duration_ms": 200},
        {"type": "observation", "duration_ms": 300},
        {"type": "recovery", "recovery": {"layer": "retry"}},
        {"type": "recovery", "recovery": {"layer": "retry"}},
        {"type": "security", "recovery": {"layer": "input_guard"}},
    ]
    econ = compute_economics(
        model="claude-sonnet-4-6",
        tokens={"input": 1000, "output": 500},
        steps=steps,
        providers_used=["anthropic/claude-sonnet-4-6"],
    )
    assert econ["toolHops"] == 3
    assert econ["p50LatencyMs"] == 200
    assert econ["p95LatencyMs"] == 300
    assert econ["recoveryByLayer"]["retry"] == 2
    assert econ["recoveryByLayer"]["input_guard"] == 1
    assert econ["recoveryCount"] == 3
    assert econ["costUsd"] > 0


def test_economics_without_split_is_labelled_lead_chain_estimate():
    # no per-provider data -> coarse lead-chain estimate, clearly labelled
    econ = compute_economics(
        model="claude-sonnet-4-6",
        tokens={"input": 1000, "output": 500},
        steps=[],
        providers_used=["anthropic/claude-haiku-4-5", "anthropic/claude-sonnet-4-6"],
    )
    assert econ["tokenAttribution"] == "lead-chain estimate"
    # everything credited to the lead chain (the misleading case we now flag)
    assert econ["tokensByProvider"]["anthropic/claude-haiku-4-5"] == 1500
    assert econ["tokensByProvider"]["anthropic/claude-sonnet-4-6"] == 0


def test_economics_with_real_split_is_measured_and_per_provider():
    # a Layer-2 fallback: tokens are split across the providers that answered
    econ = compute_economics(
        model="claude-haiku-4-5",
        tokens={"input": 1000, "output": 500},
        steps=[],
        providers_used=["anthropic/claude-haiku-4-5", "anthropic/claude-sonnet-4-6"],
        tokens_by_provider={
            "anthropic/claude-haiku-4-5": {"input": 200, "output": 100},
            "anthropic/claude-sonnet-4-6": {"input": 800, "output": 400},
        },
    )
    assert econ["tokenAttribution"] == "measured"
    assert econ["tokensByProvider"]["anthropic/claude-haiku-4-5"] == 300
    assert econ["tokensByProvider"]["anthropic/claude-sonnet-4-6"] == 1200


def test_run_finalize_attaches_economics():
    script = [LLMResponse(text="The answer is grounded and complete.", stop_reason="end_turn")]
    provider = MockProvider(script)
    chain = ProviderChain([provider], retry=RetryPolicy(retries=0), sleep=noop_sleep)
    runner = AgentRunner(chain, tools=[], sleep=noop_sleep, reflect=False)
    run = runner.run("q")
    assert "costUsd" in run.economics
    assert "p50LatencyMs" in run.economics
    assert "recoveryByLayer" in run.economics
    assert "economics" in run.to_dict()
