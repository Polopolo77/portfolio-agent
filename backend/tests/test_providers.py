"""Tests for the provider fallback chain (Layer 2) and mock provider."""

import pytest

from agent.providers import (
    LLMResponse,
    MockProvider,
    ProviderChain,
    ProviderError,
)
from agent.recovery import RetryPolicy
from tests.conftest import noop_sleep, text_response


def _chain(providers):
    return ProviderChain(providers, retry=RetryPolicy(retries=1, base_delay=0.0, jitter=0.0),
                         sleep=noop_sleep)


def test_chain_uses_first_provider_when_healthy():
    p = MockProvider([text_response("hi")], model="primary")
    chain = _chain([p])
    resp = chain.complete("sys", [{"role": "user", "content": "x"}], [])
    assert resp.text == "hi"
    assert chain.last_provider == "mock/primary"


def test_chain_retries_then_succeeds_on_same_provider():
    # fail twice (1 initial + 1 retry exhausts retries=1) -> need fail_times within budget
    p = MockProvider([text_response("recovered")], model="primary", fail_times=1)
    chain = _chain([p])
    fallbacks = []
    resp = chain.complete("s", [{"role": "user", "content": "x"}], [],
                          on_fallback=lambda f, t, e: fallbacks.append((f, t)))
    assert resp.text == "recovered"
    assert fallbacks == []  # Layer-1 retry handled it; no fallback needed


def test_chain_falls_back_to_second_provider():
    primary = MockProvider([text_response("won't be reached")], model="primary", fail_times=99)
    backup = MockProvider([text_response("from backup")], model="backup")
    chain = _chain([primary, backup])
    events = []
    resp = chain.complete("s", [{"role": "user", "content": "x"}], [],
                          on_fallback=lambda f, t, e: events.append((f, t)))
    assert resp.text == "from backup"
    assert chain.last_provider == "mock/backup"
    assert events == [("mock/primary", "mock/backup")]


def test_chain_raises_when_all_providers_fail():
    a = MockProvider([], model="a", fail_times=99)
    b = MockProvider([], model="b", fail_times=99)
    chain = _chain([a, b])
    with pytest.raises(ProviderError, match="all providers failed"):
        chain.complete("s", [{"role": "user", "content": "x"}], [])


def test_empty_chain_is_rejected():
    with pytest.raises(ValueError):
        ProviderChain([])
