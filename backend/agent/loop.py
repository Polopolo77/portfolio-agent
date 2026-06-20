"""The hand-coded ReAct loop — no LangChain, no LangGraph.

The loop is a plain ``while`` over: ask the model -> if it wants a tool, run the
tool through the recovery stack and feed the observation back -> repeat until the
model produces a final answer (or it writes a report, or a guard trips).

Every transition emits a :class:`Step` through an optional callback (the FastAPI
layer turns those into SSE events) and is persisted to :class:`Memory`. The five
recovery layers are woven into the two risky operations: model calls and tool
calls.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from .memory import Memory
from .otel import GENAI, span
from .providers import ProviderChain, LLMResponse
from .recovery import (
    CircuitOpenError,
    CircuitRegistry,
    HumanReviewRequired,
    RetryPolicy,
    ValidationError,
    retry_with_backoff,
    validate_tool_args,
)
from .reflection import HeuristicReflector, Reflector
from .schemas import Run, RunStatus, Step, StepType
from .security import SYSTEM_GUARD_CLAUSE, guard_observation
from .tools import Tool, build_tools

SYSTEM_PROMPT = """You are Research Assistant, an autonomous agent that answers \
research questions by reasoning step by step and using tools.

Operating rules:
- Think briefly before each action: state what you'll do and why.
- Use `web_search` to gather current facts and sources; triangulate with 2+ searches when it matters.
- Use `run_python` for any calculation or data manipulation — never do arithmetic in your head.
- Use `read_file` only for files inside the workspace.
- When you have enough to answer, call `write_report` exactly once with a well-structured \
Markdown report (with headings, key findings, and a short Sources list), then stop.
- Be concise and rigorous. If a tool fails or a source is missing, say so in the report rather than inventing facts.\
""" + SYSTEM_GUARD_CLAUSE

StepHook = Callable[[Step], None]


class AgentRunner:
    """Drives one research task to completion with full recovery + memory."""

    def __init__(
        self,
        chain: ProviderChain,
        tools: Optional[list[Tool]] = None,
        memory: Optional[Memory] = None,
        *,
        max_iterations: int = 12,
        tool_retry: RetryPolicy | None = None,
        circuit_threshold: int = 3,
        circuit_cooldown: float = 30.0,
        reflect: bool = True,
        reflector: Optional["Reflector"] = None,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.chain = chain
        self._report_sink: dict[str, str] = {}
        self.tools = tools or build_tools(report_sink=self._report_sink)
        self.tool_map = {t.name: t for t in self.tools}
        self.memory = memory
        self.max_iterations = max_iterations
        self.tool_retry = tool_retry or RetryPolicy(retries=2, base_delay=0.3)
        self.circuits = CircuitRegistry(circuit_threshold, circuit_cooldown, clock=clock)
        # Reflection (quality gate): critique the draft report once before
        # finalizing; if it fails, send the critique back for one corrective pass.
        self.reflect = reflect
        self.reflector = reflector or HeuristicReflector()
        self._reflected = False  # at most one corrective reflection per run
        self._sleep = sleep or time.sleep
        self.model_label = (
            getattr(chain.providers[0], "label", None)
            or getattr(chain.providers[0], "model", "model")
        )

    # ------------------------------------------------------------------ #
    def run(self, task: str, on_step: Optional[StepHook] = None) -> Run:
        run = Run(task=task, model=self.model_label)
        if self.memory:
            self.memory.upsert_run(run)

        def emit(step: Step) -> Step:
            run.add(step)
            if self.memory:
                self.memory.add_step(run.id, step)
            if on_step:
                on_step(step)
            return step

        messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
        tool_specs = [t.spec() for t in self.tools]

        try:
            for iteration in range(1, self.max_iterations + 1):
                response = self._call_model(run, messages, tool_specs, emit, iteration)
                in_t = response.usage.get("input", 0)
                out_t = response.usage.get("output", 0)
                run.tokens["input"] += in_t
                run.tokens["output"] += out_t
                # attribute these tokens to the provider that ACTUALLY answered
                # this turn, so a Layer-2 fallback produces a real per-provider
                # split rather than crediting the lead chain everything.
                answered_by = (
                    getattr(response, "provider", None)
                    or self.chain.last_provider
                    or run.model
                )
                bucket = run.tokens_by_provider.setdefault(
                    answered_by, {"input": 0, "output": 0}
                )
                bucket["input"] += in_t
                bucket["output"] += out_t
                if self.chain.last_provider and self.chain.last_provider not in run.providers_used:
                    run.providers_used.append(self.chain.last_provider)

                # the model's reasoning becomes a THOUGHT step
                if response.text:
                    emit(Step(index=0, type=StepType.THOUGHT, content=response.text,
                              tokens={"iteration": iteration}))

                if not response.wants_tools:
                    # final answer — prefer a written report if one exists
                    report = self._report_sink.get("markdown") or response.text
                    emit(Step(index=0, type=StepType.ANSWER,
                              title=self._report_sink.get("title", "Final answer"),
                              content=report, tokens={"iteration": iteration}))
                    run.finalize(RunStatus.COMPLETED, report)
                    break

                # record the assistant turn (with tool_use blocks) for the next call
                messages.append(self._assistant_turn(response))

                tool_results = []
                reflection_revise = False  # set if a failed reflection sends the draft back
                for call in response.tool_calls:
                    observation = self._dispatch_tool(run, call, emit)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": observation,
                    })
                    if call.name == "write_report":
                        # report written — read it straight from the call input so the
                        # loop doesn't depend on which write_report implementation is wired in
                        report = (call.input.get("markdown")
                                  or self._report_sink.get("markdown", ""))
                        title = (call.input.get("title")
                                 or self._report_sink.get("title", "Final report"))

                        # Quality gate: reflect once on the draft. If it fails and
                        # we still have iterations left, feed the critique back and
                        # let the model revise instead of shipping a weak report.
                        if (self.reflect and not self._reflected
                                and iteration < self.max_iterations):
                            verdict = self._reflect_on(run, task, report, emit, iteration)
                            if not verdict.ok:
                                self._reflected = True
                                tool_results[-1]["content"] = (
                                    f"[reflection] The draft report needs revision before it can "
                                    f"be finalized. Issues: {verdict.critique} "
                                    "Address these, then call write_report again with the improved report."
                                )
                                reflection_revise = True
                                break  # leave the tool loop; resend results for a corrective pass

                        emit(Step(index=0, type=StepType.ANSWER,
                                  title=title,
                                  content=report, tokens={"iteration": iteration}))
                        run.finalize(RunStatus.COMPLETED, report)
                        if self.memory:
                            self.memory.upsert_run(run)
                        return run

                messages.append({"role": "user", "content": tool_results})
                if reflection_revise:
                    continue
            else:
                # loop exhausted without a final answer -> escalate (Layer 5)
                raise HumanReviewRequired(
                    f"reached max_iterations ({self.max_iterations}) without a final report"
                )

        except HumanReviewRequired as esc:
            emit(Step(index=0, type=StepType.RECOVERY,
                      title="Escalated to human review",
                      content=esc.reason,
                      recovery={"layer": esc.layer, "detail": esc.reason}))
            run.finalize(RunStatus.NEEDS_REVIEW,
                         f"**Run flagged for human review.**\n\n{esc.reason}")
        except Exception as exc:  # truly unexpected — fail cleanly, never crash the server
            emit(Step(index=0, type=StepType.RECOVERY, title="Unrecoverable error",
                      content=str(exc), error=f"{type(exc).__name__}: {exc}",
                      recovery={"layer": "fatal", "detail": str(exc)}))
            run.finalize(RunStatus.FAILED, f"**Run failed:** {exc}")

        if self.memory:
            self.memory.upsert_run(run)
        return run

    # ------------------------------------------------------------------ #
    # model call with Layer 1 (retry) + Layer 2 (fallback) instrumentation
    # ------------------------------------------------------------------ #
    def _call_model(self, run: Run, messages, tool_specs, emit, iteration) -> LLMResponse:
        def on_retry(label, attempt, exc, delay):
            emit(Step(index=0, type=StepType.RECOVERY, title=f"Retrying model ({label})",
                      content=f"attempt {attempt} after {type(exc).__name__}; backing off {delay:.1f}s",
                      recovery={"layer": "retry", "attempt": attempt, "provider": label,
                                "detail": str(exc), "delay_ms": int(delay * 1000)}))

        def on_fallback(frm, to, exc):
            emit(Step(index=0, type=StepType.RECOVERY, title=f"Falling back: {frm} → {to}",
                      content=f"{frm} exhausted retries ({type(exc).__name__}); switching provider",
                      recovery={"layer": "fallback", "from": frm, "to": to, "detail": str(exc)}))

        # OTel GenAI span — gen_ai.* attributes per the semantic conventions.
        with span("gen_ai.chat", **{
            GENAI["system"]: "anthropic",
            GENAI["model"]: self.model_label,
            GENAI["operation"]: "chat",
            "gen_ai.request.iteration": iteration,
        }) as sp:
            def _wrapped_on_retry(label, attempt, exc, delay):
                sp.add_event("gen_ai.retry", {"attempt": attempt, "provider": label,
                                              "error": type(exc).__name__})
                on_retry(label, attempt, exc, delay)

            def _wrapped_on_fallback(frm, to, exc):
                sp.add_event("gen_ai.fallback", {"from": frm, "to": to,
                                                 "error": type(exc).__name__})
                on_fallback(frm, to, exc)

            resp = self.chain.complete(
                SYSTEM_PROMPT, messages, tool_specs,
                on_retry=_wrapped_on_retry, on_fallback=_wrapped_on_fallback,
            )
            sp.set_attribute(GENAI["input_tokens"], resp.usage.get("input", 0))
            sp.set_attribute(GENAI["output_tokens"], resp.usage.get("output", 0))
            sp.set_attribute("gen_ai.response.provider", self.chain.last_provider or "")
            sp.set_attribute("gen_ai.response.tool_calls", len(resp.tool_calls))
            return resp

    # ------------------------------------------------------------------ #
    # tool dispatch with Layer 4 (validation), Layer 3 (breaker), Layer 1 (retry)
    # ------------------------------------------------------------------ #
    def _dispatch_tool(self, run: Run, call, emit) -> str:
        tool = self.tool_map.get(call.name)
        started = time.monotonic()

        emit(Step(index=0, type=StepType.TOOL_CALL, title=call.name,
                  tool=call.name, tool_input=call.input,
                  content=f"Calling `{call.name}`"))

        if tool is None:
            msg = f"[error] unknown tool '{call.name}'"
            emit(Step(index=0, type=StepType.OBSERVATION, tool=call.name,
                      tool_output=msg, error=msg, content=msg))
            return msg

        # Layer 4 — validate arguments against the JSON schema; re-prompt on failure
        try:
            validate_tool_args(tool.input_schema, call.input)
        except ValidationError as ve:
            emit(Step(index=0, type=StepType.RECOVERY, title=f"Invalid args for {call.name}",
                      content=str(ve),
                      recovery={"layer": "validator", "tool": call.name, "detail": str(ve)}))
            msg = (f"[validation error] arguments for '{call.name}' were invalid: {ve}. "
                   "Please correct the arguments and call the tool again.")
            emit(Step(index=0, type=StepType.OBSERVATION, tool=call.name,
                      tool_output=msg, content=msg))
            return msg

        breaker = self.circuits.get(call.name)

        def on_retry(attempt, exc, delay):
            emit(Step(index=0, type=StepType.RECOVERY, title=f"Retrying tool {call.name}",
                      content=f"attempt {attempt} after {type(exc).__name__}; backing off {delay:.1f}s",
                      recovery={"layer": "retry", "tool": call.name, "attempt": attempt,
                                "detail": str(exc), "delay_ms": int(delay * 1000)}))

        # Layer 3 wraps Layer 1: breaker around the retrying call.
        # OTel GenAI tool span — tool.name + execute_tool operation.
        with span("execute_tool", **{
            GENAI["operation"]: "execute_tool",
            GENAI["tool"]: call.name,
        }) as tsp:
            def _span_on_retry(attempt, exc, delay):
                tsp.add_event("tool.retry", {"attempt": attempt, "error": type(exc).__name__})
                on_retry(attempt, exc, delay)

            try:
                output = breaker.call(
                    lambda: retry_with_backoff(
                        lambda: tool.run(**call.input),
                        self.tool_retry,
                        on_retry=_span_on_retry,
                        sleep=self._sleep,
                    )
                )
                tsp.set_attribute("tool.status", "ok")
            except CircuitOpenError as ce:
                tsp.add_event("tool.circuit_open", {"state": breaker.state})
                tsp.set_attribute("tool.status", "circuit_open")
                emit(Step(index=0, type=StepType.RECOVERY, title=f"Circuit open: {call.name}",
                          content=str(ce),
                          recovery={"layer": "circuit_breaker", "tool": call.name,
                                    "state": breaker.state, "detail": str(ce)}))
                output = (f"[circuit open] '{call.name}' is temporarily disabled after repeated "
                          "failures. Try a different approach or another tool.")
            except Exception as exc:
                tsp.set_attribute("tool.status", "error")
                tsp.add_event("tool.error", {"error": type(exc).__name__})
                output = f"[tool error] {call.name} failed: {type(exc).__name__}: {exc}"

        # Layer 0 — sanitise untrusted tool output before it re-enters the model.
        guard = guard_observation(call.name, output)
        if guard.flagged:
            emit(Step(index=0, type=StepType.SECURITY,
                      title=f"Injection neutralised in {call.name}",
                      content=guard.detail,
                      recovery={"layer": "input_guard", "tool": call.name,
                                "patterns": guard.patterns, "detail": guard.detail}))
        output = guard.safe_content

        duration_ms = int((time.monotonic() - started) * 1000)
        emit(Step(index=0, type=StepType.OBSERVATION, tool=call.name,
                  tool_output=output, duration_ms=duration_ms,
                  content=f"Observation from `{call.name}`"))
        return output

    # ------------------------------------------------------------------ #
    # Reflection — model-graded self-critique before finalizing a report
    # ------------------------------------------------------------------ #
    def _reflect_on(self, run: Run, task: str, draft: str, emit, iteration):
        """Critique the draft report and emit a REFLECTION step.

        Gathers the run's web/file observations as grounding context and asks the
        configured :class:`Reflector` whether the draft is good enough to ship.
        """
        observations = [
            s.tool_output or ""
            for s in run.steps
            if s.type == StepType.OBSERVATION and s.tool in ("web_search", "read_file")
        ]
        verdict = self.reflector.critique(task, draft, observations)
        emit(Step(
            index=0, type=StepType.REFLECTION,
            title="Self-critique passed" if verdict.ok else "Self-critique flagged the draft",
            content=verdict.critique,
            tokens={"iteration": iteration},
            recovery={"layer": "reflection", "passed": verdict.ok,
                      "checks": verdict.checks, "detail": verdict.critique},
        ))
        return verdict

    @staticmethod
    def _assistant_turn(response: LLMResponse) -> dict[str, Any]:
        content: list[dict[str, Any]] = []
        if response.text:
            content.append({"type": "text", "text": response.text})
        for call in response.tool_calls:
            content.append({"type": "tool_use", "id": call.id,
                            "name": call.name, "input": call.input})
        return {"role": "assistant", "content": content}
