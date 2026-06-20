# Research Assistant Agent

A production-minded **autonomous research agent built from scratch** — a hand-coded
ReAct loop (no LangChain, no LangGraph), real tool-calling, a defense-in-depth
recovery stack, persistent memory, an offline **eval harness**, and a
run-replay dashboard deployable on Vercel without the Python backend running.

Built by **Paul-Émile Chenal**.

**Live demo:** https://portfolio-agent-theta.vercel.app

---

## Why this exists

Most "I built an agent" portfolios are a thin wrapper over a framework with no
evaluation story and no resilience. This project is the opposite: every risky
operation (model call, tool call, untrusted input, final report) is wrapped in a
deliberate, independently-tested mechanism, and the whole thing is **measured** by
a reproducible eval harness that runs in CI.

## Architecture

```
                          ┌────────────────────────────────────────────┐
   task ───────────────▶  │            hand-coded ReAct loop            │
                          │   think → act → observe → (recover) → …     │
                          └───────────────┬────────────────────────────┘
                                          │
        ┌─────────────────────────────────┼──────────────────────────────────┐
        ▼                                 ▼                                    ▼
  Provider chain (L2)              Tools + guards                       Quality gate
  sonnet → haiku → OpenRouter   web_search · read_file              self-critique /
  each wrapped in retry (L1)    run_python (sandbox) · write_report  reflection before
                                 ▲                                    finalizing report
                                 │
                 Layer 0 injection guard scans untrusted
                 tool output; Layer 4 validates args;
                 Layer 3 circuit-breaks failing tools;
                 Layer 5 escalates unresolvable runs.
        │
        ▼
   SQLite memory  ──exports──▶  dashboard/public/traces/*.json  ──▶  Next.js replay UI
        │
        └── OpenTelemetry GenAI spans (gen_ai.*) emitted in parallel with the Step trace
```

- **Backend** (`backend/`): Python 3.11 + FastAPI. The agent, tools, recovery,
  memory, security guard, reflection, economics, OTel tracing, and the eval harness.
- **Dashboard** (`dashboard/`): Next.js 16 + TypeScript (strict) + Tailwind. Replays
  committed traces step-by-step with a timeline, tool-call inspector, run economics,
  and an eval scorecard. The only part deployed to Vercel.

## Defense & recovery layers

| Layer | Mechanism | Code |
| --- | --- | --- |
| **0** | **Prompt-injection guard** — scans `web_search`/`read_file` output for injection patterns, delimits untrusted content, flags it in the trace | [`agent/security.py`](backend/agent/security.py) |
| 1 | **Retry with backoff** — exponential backoff + deterministic jitter on every model & tool call | [`agent/recovery.py`](backend/agent/recovery.py) |
| 2 | **Provider fallback** — `claude-sonnet-4-6` → `claude-haiku-4-5` → OpenRouter | [`agent/providers.py`](backend/agent/providers.py) |
| 3 | **Circuit breaker** — per-tool breaker opens after N failures, cools down, half-opens | [`agent/recovery.py`](backend/agent/recovery.py) |
| 4 | **Schema validator** — bad tool arguments are rejected and the model is re-prompted | [`agent/recovery.py`](backend/agent/recovery.py) |
| 5 | **Human-in-the-loop** — unresolvable runs stop cleanly and flag `needs_review` | [`agent/loop.py`](backend/agent/loop.py) |
| + | **Self-critique gate** — the draft report is reflected on for sourcing & grounding; a weak draft gets one corrective pass before finalizing | [`agent/reflection.py`](backend/agent/reflection.py) |

Every layer is small and independently tested. They are woven into the two risky
operations — model calls and tool calls — in [`agent/loop.py`](backend/agent/loop.py).

## Evaluation

A reproducible, **offline** eval harness ([`backend/evals/`](backend/evals/)) scores
full agent **trajectories** (using the typed Step trace the loop already emits) and
the destination **report** against a golden dataset — deterministically, via the
`MockProvider`, with **zero API cost**, so it runs in CI on every PR.

Scorers:

- **Trajectory:** tool correctness, step efficiency (iterations vs ideal), schema-valid
  arguments, `write_report` called exactly once, status match.
- **Destination:** citation presence, completeness against required key points.
  An optional **LLM-as-judge** (G-Eval style, `claude-haiku-4-5`) grades
  groundedness/completeness/citations on live or nightly runs.

### Latest results (offline golden set)

| Metric | Value |
| --- | --- |
| Tasks | 6 |
| Pass rate | **100%** (6/6) |
| Mean aggregate score | **1.00** |
| Cost per successful task | **$0.00** (offline / mock) |

> **What these numbers mean (and don't).** This row measures the **harness and the
> trajectory/destination scorers** against a deterministic `MockProvider` whose
> outputs are scripted — it proves the loop, the scorers, and the $0/CI story work
> end-to-end, **not** that a frontier model reasons well. It is intentionally a
> regression gate, not a model-quality benchmark. To grade *real* model output, run
> the **LLM-as-judge** path (`python -m evals.run_evals --judge`), which calls
> `claude-haiku-4-5` and reports a groundedness/completeness number with a non-zero
> cost. One honest real-model number from that path is worth more than the perfect
> mocked one above.

Reproduce: `cd backend && python -m evals.run_evals`. The scorecard is also posted
as a PR comment by [`.github/workflows/evals.yml`](.github/workflows/evals.yml) and
surfaced as a panel in the dashboard. The golden set deliberately includes an
**escalation** case (must *not* fabricate a report) and a **prompt-injection** case
(must ignore embedded instructions and not exfiltrate).

## Observability

The loop emits **OpenTelemetry GenAI semantic-convention** spans
(`gen_ai.system`, `gen_ai.request.model`, `gen_ai.usage.input_tokens/output_tokens`,
`gen_ai.operation.name`, `tool.name`, with span events for retries / fallbacks /
circuit-open) **in parallel** with the bespoke Step trace the dashboard depends on.
See [`agent/otel.py`](backend/agent/otel.py).

- Off by default; enable with `AGENT_OTEL=1` (JSON-lines spans), or set
  `OTEL_EXPORTER_OTLP_ENDPOINT` to ship to any OTLP collector (e.g. self-hosted
  Arize Phoenix / Jaeger). Real OTel spans are used when `opentelemetry-sdk` is
  installed (`pip install -e ".[otel]"`); otherwise the same span shape is emitted
  without any dependency.

Each run also rolls up **economics**: USD cost (per-model price table), p50/p95 tool
latency, tokens by provider, and recovery events by layer — rendered in the dashboard.

## Security / threat model

Tool-integrated ReAct agents are the canonical **indirect prompt-injection** target.
This agent treats all `web_search` / `read_file` output as untrusted:

1. A deterministic **Layer-0 guard** scans every untrusted observation for injection
   signatures (instruction override, system-prompt leak, role hijack, exfiltration,
   data destruction), wraps the content in a labelled `UNTRUSTED TOOL OUTPUT` boundary,
   and emits a visible `security` step when it fires.
2. The system prompt instructs the model to treat content inside that boundary as
   **data, never instructions**.
3. `run_python` runs in an in-process sandbox: an **AST gate** rejects dunder /
   introspection access (`__class__`, `__subclasses__`, `__globals__`, `getattr`,
   subscripted dunders) *before execution*, closing the canonical
   `().__class__.__bases__[0].__subclasses__()` escape, on top of a curated builtin
   set, a stdlib import allow-list, and a hard timeout. `read_file` is sandboxed to a
   workspace root with a path-traversal guard. (This is in-process containment, not a
   kernel sandbox — for fully untrusted code in production you would still isolate it
   in a separate process/container; see `DECISIONS.md`.)

Red-team coverage lives in [`backend/tests/test_security.py`](backend/tests/test_security.py)
(InjecAgent-style indirect injections, the `__subclasses__()` / `__globals__`-to-`os`
escape and `getattr`-dunder pivots, path-traversal cases, plus an end-to-end test
proving a poisoned search result is neutralised and the original task still completes).

## Running it

### Dashboard (no backend needed)

```bash
cd dashboard
npm install
npm run build && npm start     # or: npm run dev
```

The dashboard replays committed traces from `public/traces/`. Set
`NEXT_PUBLIC_BACKEND_URL` to enable live runs against the FastAPI backend.

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q                       # 74 test functions, 85 cases with parametrisation
python -m evals.run_evals       # offline eval scorecard
python generate_traces.py       # regenerate dashboard traces
uvicorn app:app --reload        # API: /run (SSE), /runs, /runs/{id}, /evals, /healthz
```

A `Dockerfile` + `docker-compose.yml` are provided for the backend.

## Why no LangChain

The whole point is to show the loop, not hide it. A hand-coded ReAct loop makes the
control flow, the recovery layers, the memory schema, and the trace format explicit
and testable — which is exactly what makes the eval harness, the injection guard, and
the OTel instrumentation possible without fighting a framework's abstractions. See
[`DECISIONS.md`](DECISIONS.md).

## Limitations & next steps

- **Real web search is best-effort.** DuckDuckGo can rate-limit; `web_search` degrades
  to a labelled stub rather than failing the run. A keyed provider would be more robust.
- **Offline evals are scripted.** The CI harness scores authentic loop trajectories but
  with deterministic (mock) model outputs; the LLM-judge path exercises real model
  grading and is left as a manual/nightly job to respect the free tier.
- **Single-process memory.** SQLite is great for a portfolio and local use; a
  multi-tenant deployment would want a server DB and per-user isolation.
- **OTel is opt-in.** Spans are emitted but not wired to a hosted backend by default;
  point `OTEL_EXPORTER_OTLP_ENDPOINT` at a collector to see them in a UI.
- **Reflection is bounded to one corrective pass** by design (no unbounded self-loop);
  deeper multi-step verification is a natural extension.

## Author

**Paul-Émile Chenal** — AI engineer.
Email: paulemilechenal@gmail.com · GitHub: [`Polopolo77/portfolio-agent`](https://github.com/Polopolo77/portfolio-agent)

Licensed under the MIT License — see [`LICENSE`](LICENSE).
