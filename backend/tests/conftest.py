"""Shared pytest fixtures and helpers (deterministic, no network, no API keys)."""

import os
import sys

# make the `agent` package importable when pytest is run from backend/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from agent.providers import LLMResponse, ToolCall, MockProvider, ProviderChain
from agent.recovery import RetryPolicy


def noop_sleep(_seconds):
    """Replace time.sleep so backoff is instant in tests."""
    return None


class FakeClock:
    """Manually-advanced monotonic clock for circuit-breaker tests."""

    def __init__(self, start=0.0):
        self.t = start

    def __call__(self):
        return self.t

    def advance(self, dt):
        self.t += dt


def text_response(text, **kw):
    return LLMResponse(text=text, stop_reason="end_turn", **kw)


def tool_response(name, tool_input, *, text="", call_id="call_1"):
    return LLMResponse(
        text=text,
        tool_calls=[ToolCall(id=call_id, name=name, input=tool_input)],
        stop_reason="tool_use",
    )


@pytest.fixture
def fast_retry():
    return RetryPolicy(retries=2, base_delay=0.01, factor=2.0, jitter=0.0)


@pytest.fixture
def mock_chain_factory():
    """Build a ProviderChain around a MockProvider with instant backoff."""

    def _factory(script, **provider_kw):
        provider = MockProvider(script, **provider_kw)
        chain = ProviderChain([provider], retry=RetryPolicy(retries=2, base_delay=0.0, jitter=0.0),
                              sleep=noop_sleep)
        return chain, provider

    return _factory
