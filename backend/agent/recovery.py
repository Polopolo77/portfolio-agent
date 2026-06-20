"""The 5-layer error-recovery system.

This module implements the runtime resilience that makes the agent robust:

    Layer 1  retry_with_backoff   per-call retry with exponential backoff + jitter
    Layer 2  provider fallback    (see providers.ProviderChain — chains models)
    Layer 3  CircuitBreaker       per-tool breaker: open after N failures, cool down
    Layer 4  validate_tool_args   JSON-schema validation -> re-prompt the model
    Layer 5  HumanReviewRequired  clean escape hatch -> flag run as needs_review

Each layer is deliberately small and independently testable.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, TypeVar

try:  # jsonschema is a hard dep but keep import resilient for trimmed installs
    import jsonschema
    from jsonschema import Draft7Validator
except Exception:  # pragma: no cover
    jsonschema = None
    Draft7Validator = None

T = TypeVar("T")

# Deterministic-friendly sleeper: tests inject a no-op so backoff is instant.
_DEFAULT_SLEEP = time.sleep


# --------------------------------------------------------------------------- #
# Layer 5 — human-in-the-loop escape hatch
# --------------------------------------------------------------------------- #
class HumanReviewRequired(Exception):
    """Raised to stop the run cleanly and flag it as needs_review.

    Carries a human-readable reason that surfaces in the trace and dashboard.
    """

    def __init__(self, reason: str, *, layer: str = "human_in_the_loop"):
        super().__init__(reason)
        self.reason = reason
        self.layer = layer


# --------------------------------------------------------------------------- #
# Layer 1 — retry with exponential backoff + jitter
# --------------------------------------------------------------------------- #
@dataclass
class RetryPolicy:
    retries: int = 3
    base_delay: float = 0.4
    factor: float = 2.0
    max_delay: float = 8.0
    jitter: float = 0.1

    def delay_for(self, attempt: int) -> float:
        # attempt is 1-based for the first *retry*
        raw = self.base_delay * (self.factor ** (attempt - 1))
        # deterministic jitter derived from the attempt (no Math.random reliance)
        wobble = self.jitter * (((attempt * 2654435761) % 1000) / 1000.0)
        return min(self.max_delay, raw) + wobble


def retry_with_backoff(
    func: Callable[[], T],
    policy: RetryPolicy | None = None,
    *,
    retry_on: tuple[type[Exception], ...] = (Exception,),
    on_retry: Optional[Callable[[int, Exception, float], None]] = None,
    sleep: Callable[[float], None] = _DEFAULT_SLEEP,
) -> T:
    """Call ``func`` retrying on failure with exponential backoff.

    ``on_retry(attempt, error, delay)`` is invoked before each wait so callers
    can record a Layer-1 recovery step in the trace. Re-raises the last error
    once retries are exhausted.
    """
    policy = policy or RetryPolicy()
    last_exc: Optional[Exception] = None
    for attempt in range(1, policy.retries + 2):  # initial try + N retries
        try:
            return func()
        except HumanReviewRequired:
            raise  # never retry a deliberate escalation
        except retry_on as exc:  # noqa: PERF203
            last_exc = exc
            if attempt >= policy.retries + 1:
                break
            delay = policy.delay_for(attempt)
            if on_retry:
                on_retry(attempt, exc, delay)
            sleep(delay)
    assert last_exc is not None
    raise last_exc


# --------------------------------------------------------------------------- #
# Layer 3 — per-tool circuit breaker
# --------------------------------------------------------------------------- #
class CircuitOpenError(Exception):
    """Raised when a tool's circuit breaker is open and rejects the call."""


@dataclass
class CircuitBreaker:
    """Classic three-state breaker: closed -> open -> half-open.

    Opens after ``threshold`` consecutive failures. While open, calls fail fast
    for ``cooldown`` seconds, then a single trial call is allowed (half-open).
    A success closes the breaker; a failure re-opens it.
    """

    name: str
    threshold: int = 3
    cooldown: float = 30.0
    _failures: int = 0
    _opened_at: Optional[float] = None
    _clock: Callable[[], float] = field(default=time.monotonic, repr=False)

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if (self._clock() - self._opened_at) >= self.cooldown:
            return "half_open"
        return "open"

    def allow(self) -> bool:
        return self.state in ("closed", "half_open")

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self.threshold and self._opened_at is None:
            self._opened_at = self._clock()
        elif self.state == "half_open":
            # trial failed -> re-arm the cooldown window
            self._opened_at = self._clock()

    def call(self, func: Callable[[], T]) -> T:
        if not self.allow():
            raise CircuitOpenError(
                f"circuit '{self.name}' is open after {self._failures} failures"
            )
        try:
            result = func()
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result


class CircuitRegistry:
    """Lazily-created breakers keyed by tool name."""

    def __init__(self, threshold: int = 3, cooldown: float = 30.0, clock=time.monotonic):
        self._threshold = threshold
        self._cooldown = cooldown
        self._clock = clock
        self._breakers: dict[str, CircuitBreaker] = {}

    def get(self, name: str) -> CircuitBreaker:
        if name not in self._breakers:
            self._breakers[name] = CircuitBreaker(
                name, self._threshold, self._cooldown, _clock=self._clock
            )
        return self._breakers[name]


# --------------------------------------------------------------------------- #
# Layer 4 — output / argument validation against the tool JSON schema
# --------------------------------------------------------------------------- #
class ValidationError(Exception):
    """Raised when tool arguments fail their JSON schema (triggers a re-prompt)."""


def validate_tool_args(schema: dict[str, Any], args: dict[str, Any]) -> None:
    """Validate ``args`` against a tool's ``input_schema``.

    Raises :class:`ValidationError` with a model-friendly message on failure so
    the loop can feed it back and ask the model to correct itself (Layer 4).
    """
    if Draft7Validator is None:  # pragma: no cover - defensive
        # minimal required-field fallback if jsonschema is unavailable
        for key in schema.get("required", []):
            if key not in args:
                raise ValidationError(f"missing required field '{key}'")
        return
    validator = Draft7Validator(schema)
    errors = sorted(validator.iter_errors(args), key=lambda e: list(e.path))
    if errors:
        msgs = []
        for e in errors:
            loc = "/".join(str(p) for p in e.path) or "<root>"
            msgs.append(f"{loc}: {e.message}")
        raise ValidationError("; ".join(msgs))
