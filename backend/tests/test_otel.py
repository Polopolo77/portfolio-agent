"""Tests for the OpenTelemetry GenAI tracing facade."""

import importlib
import json

import pytest

import agent.otel as otel_mod


@pytest.fixture
def json_tracer(tmp_path, monkeypatch):
    """Force the dependency-free JSON tracer writing to a temp file."""
    out = tmp_path / "spans.jsonl"
    monkeypatch.setenv("AGENT_OTEL", "1")
    monkeypatch.setenv("AGENT_OTEL_FILE", str(out))
    # also force the JSON backend even if opentelemetry-sdk happens to be present
    monkeypatch.setattr(otel_mod, "_try_real_tracer", lambda: None)
    mod = importlib.reload(otel_mod)
    monkeypatch.setattr(mod, "_try_real_tracer", lambda: None)
    mod._ENABLED = True
    mod._tracer = None
    yield mod, out
    mod._tracer = None


def _read_spans(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_json_tracer_emits_span_with_genai_attributes(json_tracer):
    mod, out = json_tracer
    with mod.span("gen_ai.chat", **{mod.GENAI["model"]: "claude-sonnet-4-6"}) as s:
        s.set_attribute(mod.GENAI["input_tokens"], 100)
        s.set_attribute(mod.GENAI["output_tokens"], 20)
        s.add_event("gen_ai.retry", {"attempt": 1})

    spans = _read_spans(out)
    assert len(spans) == 1
    sp = spans[0]
    assert sp["span"] == "gen_ai.chat"
    assert sp["attributes"]["gen_ai.request.model"] == "claude-sonnet-4-6"
    assert sp["attributes"]["gen_ai.usage.input_tokens"] == 100
    assert any(e["name"] == "gen_ai.retry" for e in sp["events"])
    assert "duration_ms" in sp


def test_disabled_tracer_is_noop(monkeypatch):
    monkeypatch.setenv("AGENT_OTEL", "0")
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    mod = importlib.reload(otel_mod)
    mod._tracer = None
    # should not raise and should produce no output
    with mod.span("gen_ai.chat", foo="bar") as s:
        s.set_attribute("x", 1)
        s.add_event("e")


def test_loop_runs_with_otel_enabled(tmp_path, monkeypatch):
    """End-to-end: the loop emits model + tool spans when OTel is on."""
    out = tmp_path / "spans.jsonl"
    monkeypatch.setenv("AGENT_OTEL", "1")
    monkeypatch.setenv("AGENT_OTEL_FILE", str(out))
    importlib.reload(otel_mod)
    otel_mod._tracer = None
    monkeypatch.setattr(otel_mod, "_try_real_tracer", lambda: None)

    # import after env is set so the loop picks up the facade
    import agent.loop as loop_mod
    importlib.reload(loop_mod)
    from agent.providers import LLMResponse, MockProvider, ProviderChain, ToolCall
    from agent.recovery import RetryPolicy
    from agent.tools import Tool

    sink = {}
    tools = [
        Tool("web_search", "s", {"type": "object", "properties": {"query": {"type": "string"}},
             "required": ["query"], "additionalProperties": False}, lambda **k: "result text"),
        Tool("write_report", "w", {"type": "object",
             "properties": {"title": {"type": "string"}, "markdown": {"type": "string"}},
             "required": ["title", "markdown"], "additionalProperties": False},
             lambda title, markdown: sink.update({"md": markdown}) or "saved"),
    ]
    script = [
        LLMResponse(tool_calls=[ToolCall("1", "web_search", {"query": "x"})], stop_reason="tool_use"),
        LLMResponse(tool_calls=[ToolCall("2", "write_report",
                    {"title": "T", "markdown": "# T\n\nGrounded result text body that is sufficiently "
                     "long to pass the heuristic reflection gate with several words.\n\n## Sources\n- web"})],
                    stop_reason="tool_use"),
    ]
    chain = ProviderChain([MockProvider(script)], retry=RetryPolicy(retries=0), sleep=lambda _: None)
    runner = loop_mod.AgentRunner(chain, tools=tools, sleep=lambda _: None,
                                  tool_retry=RetryPolicy(retries=0, base_delay=0.0))
    run = runner.run("q")
    assert run.status.value == "completed"

    spans = _read_spans(out)
    names = {s["span"] for s in spans}
    assert "gen_ai.chat" in names
    assert "execute_tool" in names

    # reload loop with otel back to default for the rest of the suite
    monkeypatch.delenv("AGENT_OTEL", raising=False)
    importlib.reload(otel_mod)
    importlib.reload(loop_mod)
