# Design decisions

This document records the engineering decisions behind the Research Assistant
agent and why they were made. It complements the code, which is the source of
truth.

## From-scratch ReAct loop (no LangChain / LangGraph)

The loop is a plain `while` over *think → act → observe → recover → repeat*
([`agent/loop.py`](backend/agent/loop.py)). The goal of the project is to
**demonstrate** the agent's mechanics, not hide them behind a framework. Hand
coding the loop buys three concrete things:

- **A typed, stable trace.** Every transition is a `Step` ([`agent/schemas.py`](backend/agent/schemas.py))
  with a fixed shape. The dashboard, the SQLite store, the eval harness, and the
  OTel emitter all consume that one schema. A framework's opaque callbacks would
  make this far harder.
- **Recovery woven into exactly two call sites.** Because the loop is explicit,
  the five recovery layers (plus the Layer-0 guard and the reflection gate) attach
  cleanly to model calls and tool calls — and each is independently testable.
- **No abstraction tax** when adding the eval harness, the injection guard, or
  OpenTelemetry instrumentation.

## Recovery strategy: small, independent, layered

Resilience is split into one mechanism per failure mode, each in its own small,
testable unit ([`agent/recovery.py`](backend/agent/recovery.py)):

1. **Retry + backoff** for transient errors. Jitter is *deterministic* (derived
   from the attempt number) so tests and traces are reproducible.
2. **Provider fallback** so a single overloaded model never kills a run. All
   providers normalise to one `LLMResponse` shape, keeping the loop
   provider-agnostic.
3. **Circuit breaker per tool** so a persistently-failing tool fails fast instead
   of burning the iteration budget; it half-opens after a cooldown driven by an
   injectable clock (deterministic in tests).
4. **Schema validation** before a tool ever runs — invalid arguments are turned
   into a model-friendly message and the model is re-prompted, rather than
   crashing or running a tool with garbage input.
5. **Human-in-the-loop escape** — when the loop can't converge (max iterations),
   it stops cleanly and flags `needs_review` instead of fabricating an answer.

The layers compose: the tool path is *breaker(retry(tool))*, and the model path
is *fallback(retry(provider))*.

## Layer 0 — prompt-injection guard (added)

Tool-integrated ReAct agents are the canonical indirect-injection target, so
untrusted tool output is treated as hostile by default
([`agent/security.py`](backend/agent/security.py)). The guard is **deterministic
and pre-LLM**: it scans `web_search`/`read_file` output for injection signatures,
wraps the content in a labelled `UNTRUSTED TOOL OUTPUT` boundary, and emits a
visible `security` step. It **neutralises by delimiting and flagging rather than
blocking**, so a noisy page can't brick a run — defense without brittleness. The
system prompt is updated to honour the boundary.

## Self-critique / reflection gate (added)

Before a report is finalized, a reflector critiques the draft against the task
and the agent's own observations ([`agent/reflection.py`](backend/agent/reflection.py)).
A weak draft (no sources, too short, ungrounded) triggers **one** corrective pass
instead of shipping. Two implementations: a deterministic `HeuristicReflector`
(offline, used in tests and trace generation) and an `LLMReflector` (cheap judge
model, used for live runs, with a heuristic fallback so the judge can never break
a run). It is bounded to a single corrective pass — no unbounded self-loop.

## Memory schema

Two tables, fully indexed, no ORM ([`agent/memory.py`](backend/agent/memory.py)):

- `runs` — one row per run with status, tokens, derived `stats`, `providers`, and
  a derived `economics` block (cost / latency / token split / recovery-by-layer).
- `steps` — one row per `Step`, keyed `(run_id, idx)`, written **as the run
  happens**. That gives a durable, replayable trace and a resumable run record.

Migrations are additive and idempotent (`_migrate`) so older databases pick up new
columns (e.g. `economics_json`) without a destructive rebuild.

## Evaluation harness (added)

The single strongest portfolio differentiator. The harness
([`backend/evals/`](backend/evals/)) scores authentic loop trajectories — produced
by the **real** `AgentRunner` driven by a scripted `MockProvider` — against a golden
JSONL dataset, **offline and deterministically**, so it runs free in CI on every PR.
It separates **trajectory** scorers (path quality) from **destination** scorers
(report quality), and exposes an optional LLM-judge for live/nightly grading. The
headline metric is **cost per successful task** — the number an operator actually
cares about. CI posts the scorecard as a PR comment and the dashboard renders it.

## Observability: OpenTelemetry GenAI conventions (added)

The loop already captured everything the OTel GenAI semantic conventions want, so
those are emitted as spans **in parallel** with the Step trace
([`agent/otel.py`](backend/agent/otel.py)) — `gen_ai.*` attributes plus span events
for retries / fallbacks / circuit-open. It uses the real `opentelemetry-sdk` if
installed and otherwise a zero-dependency JSON-lines fallback with the identical
span shape, so instrumentation is portable and the build never depends on a heavy
package. Off by default to keep tests and trace generation quiet.

## Dashboard works without the backend

The Vercel deploy must be usable with no Python server, so the dashboard replays
committed `public/traces/*.json` (generated offline by `generate_traces.py` driving
the real loop). Live runs are opt-in via `NEXT_PUBLIC_BACKEND_URL`. TypeScript is
strict throughout.

— Paul-Émile Chenal
