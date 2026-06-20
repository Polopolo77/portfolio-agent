"""Tests for the recovery primitives: retry/backoff, circuit breaker, validation."""

import pytest

from agent.recovery import (
    CircuitBreaker,
    CircuitOpenError,
    CircuitRegistry,
    HumanReviewRequired,
    RetryPolicy,
    ValidationError,
    retry_with_backoff,
    validate_tool_args,
)
from tests.conftest import FakeClock, noop_sleep


# --------------------------------------------------------------------------- #
# Layer 1 — retry with backoff
# --------------------------------------------------------------------------- #
def test_retry_succeeds_after_transient_failures():
    calls = {"n": 0}
    retries_seen = []

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError("transient")
        return "ok"

    out = retry_with_backoff(
        flaky,
        RetryPolicy(retries=3, base_delay=0.0, jitter=0.0),
        on_retry=lambda a, e, d: retries_seen.append(a),
        sleep=noop_sleep,
    )
    assert out == "ok"
    assert calls["n"] == 3
    assert retries_seen == [1, 2]  # two retries recorded before success


def test_retry_reraises_after_exhaustion():
    def always_fail():
        raise RuntimeError("nope")

    with pytest.raises(RuntimeError, match="nope"):
        retry_with_backoff(always_fail, RetryPolicy(retries=2, base_delay=0.0), sleep=noop_sleep)


def test_retry_does_not_retry_human_review():
    calls = {"n": 0}

    def escalate():
        calls["n"] += 1
        raise HumanReviewRequired("stop")

    with pytest.raises(HumanReviewRequired):
        retry_with_backoff(escalate, RetryPolicy(retries=5), sleep=noop_sleep)
    assert calls["n"] == 1  # escalation is never retried


def test_backoff_delay_is_exponential_and_capped():
    policy = RetryPolicy(retries=5, base_delay=1.0, factor=2.0, max_delay=8.0, jitter=0.0)
    delays = [policy.delay_for(a) for a in range(1, 6)]
    assert delays == [1.0, 2.0, 4.0, 8.0, 8.0]  # doubles, then capped


# --------------------------------------------------------------------------- #
# Layer 3 — circuit breaker
# --------------------------------------------------------------------------- #
def test_circuit_opens_after_threshold():
    clock = FakeClock()
    cb = CircuitBreaker("web_search", threshold=3, cooldown=30.0, _clock=clock)

    def boom():
        raise IOError("down")

    for _ in range(3):
        with pytest.raises(IOError):
            cb.call(boom)
    assert cb.state == "open"
    # while open, calls fail fast without invoking the function
    with pytest.raises(CircuitOpenError):
        cb.call(boom)


def test_circuit_half_opens_then_closes_on_success():
    clock = FakeClock()
    cb = CircuitBreaker("tool", threshold=2, cooldown=10.0, _clock=clock)
    for _ in range(2):
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("x")))
    assert cb.state == "open"

    clock.advance(11.0)  # cooldown elapsed
    assert cb.state == "half_open"
    assert cb.call(lambda: "recovered") == "recovered"
    assert cb.state == "closed"


def test_circuit_reopens_if_trial_fails():
    clock = FakeClock()
    cb = CircuitBreaker("tool", threshold=1, cooldown=5.0, _clock=clock)
    with pytest.raises(ValueError):
        cb.call(lambda: (_ for _ in ()).throw(ValueError("x")))
    assert cb.state == "open"
    clock.advance(6.0)
    assert cb.state == "half_open"
    with pytest.raises(ValueError):
        cb.call(lambda: (_ for _ in ()).throw(ValueError("again")))
    # trial failed -> cooldown window re-armed
    assert cb.state == "open"


def test_registry_returns_one_breaker_per_name():
    reg = CircuitRegistry(threshold=2)
    a1 = reg.get("web_search")
    a2 = reg.get("web_search")
    b = reg.get("run_python")
    assert a1 is a2
    assert a1 is not b


# --------------------------------------------------------------------------- #
# Layer 4 — JSON schema validation
# --------------------------------------------------------------------------- #
SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string"},
        "max_results": {"type": "integer", "minimum": 1, "maximum": 10},
    },
    "required": ["query"],
    "additionalProperties": False,
}


def test_validate_accepts_good_args():
    validate_tool_args(SCHEMA, {"query": "hello", "max_results": 5})  # no raise


def test_validate_rejects_missing_required():
    with pytest.raises(ValidationError) as ei:
        validate_tool_args(SCHEMA, {"max_results": 5})
    assert "query" in str(ei.value)


def test_validate_rejects_wrong_type():
    with pytest.raises(ValidationError):
        validate_tool_args(SCHEMA, {"query": 123})


def test_validate_rejects_unknown_field():
    with pytest.raises(ValidationError):
        validate_tool_args(SCHEMA, {"query": "x", "bogus": True})
