"""LLM providers and the fallback chain (recovery Layer 2).

A ``Provider`` turns a list of messages + tool specs into a normalised
:class:`LLMResponse`. The :class:`ProviderChain` tries providers in order,
wrapping each in Layer-1 retry, and falls through to the next on hard failure —
e.g. ``claude-sonnet-4-6`` -> ``claude-haiku-4-5`` -> an OpenRouter model.

All providers return the SAME shape so the ReAct loop is provider-agnostic.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .recovery import RetryPolicy, retry_with_backoff


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMResponse:
    """Normalised model output across providers."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"  # "tool_use" | "end_turn" | "max_tokens"
    usage: dict[str, int] = field(default_factory=lambda: {"input": 0, "output": 0})
    provider: str = ""
    model: str = ""

    @property
    def wants_tools(self) -> bool:
        return self.stop_reason == "tool_use" and bool(self.tool_calls)


class ProviderError(Exception):
    """A recoverable provider failure (network, rate-limit, 5xx)."""


# --------------------------------------------------------------------------- #
# Anthropic
# --------------------------------------------------------------------------- #
class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str, api_key: Optional[str] = None, max_tokens: int = 2048):
        self.model = model
        self.max_tokens = max_tokens
        self._api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self._client = None

    @property
    def label(self) -> str:
        return f"anthropic/{self.model}"

    def _ensure_client(self):
        if self._client is None:
            if not self._api_key:
                raise ProviderError("ANTHROPIC_API_KEY not set")
            import anthropic

            self._client = anthropic.Anthropic(api_key=self._api_key)
        return self._client

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse:
        client = self._ensure_client()
        try:
            resp = client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=messages,
                tools=tools,
            )
        except Exception as exc:  # normalise to a recoverable error
            raise ProviderError(f"anthropic call failed: {type(exc).__name__}: {exc}") from exc

        text_parts, tool_calls = [], []
        for block in resp.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(id=block.id, name=block.name, input=dict(block.input)))
        return LLMResponse(
            text="".join(text_parts).strip(),
            tool_calls=tool_calls,
            stop_reason=resp.stop_reason or "end_turn",
            usage={"input": resp.usage.input_tokens, "output": resp.usage.output_tokens},
            provider=self.name,
            model=self.model,
        )


# --------------------------------------------------------------------------- #
# OpenRouter (final fallback) — OpenAI-compatible tool calling over httpx
# --------------------------------------------------------------------------- #
class OpenRouterProvider:
    name = "openrouter"

    def __init__(self, model: str, api_key: Optional[str] = None, max_tokens: int = 2048):
        self.model = model
        self.max_tokens = max_tokens
        self._api_key = api_key or os.environ.get("OPENROUTER_API_KEY")

    @property
    def label(self) -> str:
        return f"openrouter/{self.model}"

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse:
        if not self._api_key:
            raise ProviderError("OPENROUTER_API_KEY not set")
        import httpx

        # translate Anthropic-style messages/tools to OpenAI chat format
        oai_messages = [{"role": "system", "content": system}]
        for m in messages:
            oai_messages.append(_anthropic_msg_to_openai(m))
        oai_tools = [
            {"type": "function", "function": {
                "name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
            for t in tools
        ]
        try:
            r = httpx.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self.model, "max_tokens": self.max_tokens,
                      "messages": oai_messages, "tools": oai_tools},
                timeout=60,
            )
            r.raise_for_status()
            data = r.json()
        except Exception as exc:
            raise ProviderError(f"openrouter call failed: {type(exc).__name__}: {exc}") from exc

        choice = data["choices"][0]["message"]
        tool_calls = []
        for tc in choice.get("tool_calls", []) or []:
            fn = tc["function"]
            args = fn.get("arguments") or "{}"
            tool_calls.append(ToolCall(id=tc["id"], name=fn["name"], input=json.loads(args)))
        usage = data.get("usage", {})
        return LLMResponse(
            text=(choice.get("content") or "").strip(),
            tool_calls=tool_calls,
            stop_reason="tool_use" if tool_calls else "end_turn",
            usage={"input": usage.get("prompt_tokens", 0), "output": usage.get("completion_tokens", 0)},
            provider=self.name,
            model=self.model,
        )


def _anthropic_msg_to_openai(m: dict) -> dict:
    """Best-effort translation of an Anthropic message to OpenAI chat format."""
    content = m["content"]
    if isinstance(content, str):
        return {"role": m["role"], "content": content}
    # flatten content blocks into text (sufficient for the fallback path)
    parts = []
    for block in content:
        if block.get("type") == "text":
            parts.append(block["text"])
        elif block.get("type") == "tool_result":
            parts.append(str(block.get("content", "")))
        elif block.get("type") == "tool_use":
            parts.append(f"[called {block.get('name')} with {json.dumps(block.get('input', {}))}]")
    return {"role": m["role"], "content": "\n".join(parts)}


# --------------------------------------------------------------------------- #
# Mock provider — drives tests and offline trace generation deterministically
# --------------------------------------------------------------------------- #
class MockProvider:
    """Replays a scripted list of :class:`LLMResponse` objects.

    A script entry may be a callable ``(system, messages, tools) -> LLMResponse``
    (to react to observations) or a literal response. Optionally raises a
    sequence of failures first to exercise the recovery layers.
    """

    name = "mock"

    def __init__(self, script: list, model: str = "mock-model", fail_times: int = 0,
                 fail_with: Exception | None = None):
        self.model = model
        self._script = list(script)
        self._i = 0
        self._fail_times = fail_times
        self._fail_with = fail_with or ProviderError("mock transient failure")
        self.calls = 0

    @property
    def label(self) -> str:
        return f"mock/{self.model}"

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse:
        self.calls += 1
        if self._fail_times > 0:
            self._fail_times -= 1
            raise self._fail_with
        if self._i >= len(self._script):
            return LLMResponse(text="Done.", stop_reason="end_turn", provider=self.name, model=self.model)
        item = self._script[self._i]
        self._i += 1
        resp = item(system, messages, tools) if callable(item) else item
        resp.provider, resp.model = self.name, self.model
        return resp


# --------------------------------------------------------------------------- #
# Layer 2 — the fallback chain
# --------------------------------------------------------------------------- #
class ProviderChain:
    """Try each provider in order (each wrapped in Layer-1 retry); fall through
    to the next provider on failure. Records which provider answered."""

    def __init__(self, providers: list, retry: RetryPolicy | None = None,
                 sleep: Callable[[float], None] | None = None):
        if not providers:
            raise ValueError("ProviderChain needs at least one provider")
        self.providers = providers
        self.retry = retry or RetryPolicy(retries=2, base_delay=0.3)
        self._sleep = sleep
        self.last_provider: Optional[str] = None

    def complete(
        self,
        system: str,
        messages: list[dict],
        tools: list[dict],
        *,
        on_retry: Optional[Callable[[str, int, Exception, float], None]] = None,
        on_fallback: Optional[Callable[[str, str, Exception], None]] = None,
    ) -> LLMResponse:
        last_exc: Optional[Exception] = None
        for idx, provider in enumerate(self.providers):
            def _attempt(p=provider):
                return p.complete(system, messages, tools)

            try:
                resp = retry_with_backoff(
                    _attempt,
                    self.retry,
                    retry_on=(ProviderError,),
                    on_retry=(lambda a, e, d, lbl=provider.label: on_retry(lbl, a, e, d)) if on_retry else None,
                    sleep=self._sleep or __import__("time").sleep,
                )
                self.last_provider = provider.label
                return resp
            except Exception as exc:  # exhausted retries on this provider
                last_exc = exc
                nxt = self.providers[idx + 1].label if idx + 1 < len(self.providers) else None
                if nxt and on_fallback:
                    on_fallback(provider.label, nxt, exc)
                continue
        raise ProviderError(f"all providers failed; last error: {last_exc}")
