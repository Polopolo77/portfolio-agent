"""Run economics — turn the raw token/latency data the loop already captures
into the headline numbers an operator (or interviewer) actually probes:

    * USD cost of a run, from a small per-model price table
    * p50 / p95 step latency across tool observations
    * token split by provider
    * a count of recovery events broken down by layer

All of this is *derived* from the :class:`Step` trace — nothing new needs to be
measured at the call sites — so it stays cheap and deterministic, and the same
function powers both the SQLite store and the offline JSON traces the dashboard
replays.
"""

from __future__ import annotations

from typing import Any

# --------------------------------------------------------------------------- #
# Per-model price table (USD per 1M tokens, input / output).
# Figures are list prices for the models this agent actually chains through;
# kept as a plain dict so it is trivial to audit and update. A model not in the
# table falls back to a conservative default rather than reporting $0.
# --------------------------------------------------------------------------- #
PRICE_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "anthropic/claude-3.5-sonnet": (3.00, 15.00),
    "mock-model": (0.0, 0.0),
}
_DEFAULT_PRICE = (3.00, 15.00)


def _price_for(model: str) -> tuple[float, float]:
    if model in PRICE_PER_MTOK:
        return PRICE_PER_MTOK[model]
    # tolerate "provider/model" labels and minor suffixes
    bare = model.split("/")[-1]
    if bare in PRICE_PER_MTOK:
        return PRICE_PER_MTOK[bare]
    for key, price in PRICE_PER_MTOK.items():
        if bare.startswith(key) or key in bare:
            return price
    return _DEFAULT_PRICE


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """USD cost of `input_tokens`/`output_tokens` for `model`."""
    pin, pout = _price_for(model)
    return round((input_tokens * pin + output_tokens * pout) / 1_000_000, 6)


def _percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (0..100). Returns 0.0 for an empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = max(1, min(len(ordered), int(round(pct / 100 * len(ordered) + 0.5))))
    return float(ordered[rank - 1])


def compute_economics(
    *,
    model: str,
    tokens: dict[str, int],
    steps: list[dict[str, Any]],
    providers_used: list[str],
    tokens_by_provider: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    """Roll a run's steps up into the economics block the dashboard renders.

    ``steps`` are plain dicts (already serialised) so this works identically for
    a live :class:`Run` and for the committed JSON traces.
    """
    input_t = int(tokens.get("input", 0))
    output_t = int(tokens.get("output", 0))

    # latency over completed tool observations (the hops that actually do work)
    latencies = [
        float(s["duration_ms"])
        for s in steps
        if s.get("type") == "observation" and s.get("duration_ms") is not None
    ]

    # Tokens per provider. Prefer the real, per-turn attribution captured by the
    # loop (so a Layer-2 fallback shows the split between the providers that
    # actually answered). Only when that is unavailable do we fall back to the
    # coarse lead-chain estimate — and we label it so the panel never silently
    # misrepresents a fallback run.
    by_provider: dict[str, int] = {}
    attribution = "measured"
    if tokens_by_provider:
        for prov, t in tokens_by_provider.items():
            by_provider[prov] = int(t.get("input", 0)) + int(t.get("output", 0))
    else:
        attribution = "lead-chain estimate"
        for p in providers_used or [model]:
            by_provider[p] = 0
        lead = (providers_used or [model])[0]
        by_provider.setdefault(lead, 0)
        by_provider[lead] = input_t + output_t  # whole-run total credited to the lead chain

    # recovery events grouped by layer
    by_layer: dict[str, int] = {}
    for s in steps:
        rec = s.get("recovery")
        if isinstance(rec, dict):
            layer = str(rec.get("layer", "unknown"))
            by_layer[layer] = by_layer.get(layer, 0) + 1

    total_cost = cost_usd(model, input_t, output_t)
    return {
        "costUsd": total_cost,
        "p50LatencyMs": round(_percentile(latencies, 50), 1),
        "p95LatencyMs": round(_percentile(latencies, 95), 1),
        "toolHops": len(latencies),
        "tokensByProvider": by_provider,
        "tokenAttribution": attribution,
        "recoveryByLayer": by_layer,
        "recoveryCount": sum(by_layer.values()),
    }
