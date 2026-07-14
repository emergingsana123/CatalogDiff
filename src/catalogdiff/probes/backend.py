"""Model backends the probe engine can call.

A ModelBackend is the only place a credential or a real API call exists.
Everything above it (probes, linker, stats) is backend-agnostic so tests
can inject a FakeBackend and never touch the network or a key.
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from pydantic import BaseModel

from catalogdiff.probes.errors import CredentialsMissingError


class BackendResponse(BaseModel):
    output_text: str
    input_tokens: int
    output_tokens: int
    stop_reason: str
    truncated: bool
    tool_call_count: int = 0
    reasoning_invoked: bool = False


class ModelBackend(Protocol):
    def complete(
        self,
        prompt: str,
        max_tokens: int,
        *,
        tools: list[dict] | None = None,
        tool_choice: dict | None = None,
        thinking_budget: int | None = None,
    ) -> BackendResponse: ...


class AnthropicBackend:
    """Calls the Anthropic Messages API. Requires ANTHROPIC_API_KEY in the environment
    (or a .env file in the current directory or an ancestor of it — see probes/dotenv_support.py).
    """

    ENV_VAR = "ANTHROPIC_API_KEY"

    def __init__(self, model: str):
        from catalogdiff.probes.dotenv_support import load_dotenv_if_available

        load_dotenv_if_available()

        api_key = os.environ.get(self.ENV_VAR)
        if not api_key:
            raise CredentialsMissingError(self.ENV_VAR)
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    def complete(
        self,
        prompt: str,
        max_tokens: int,
        *,
        tools: list[dict] | None = None,
        tool_choice: dict | None = None,
        thinking_budget: int | None = None,
    ) -> BackendResponse:
        kwargs: dict[str, Any] = {}
        if tools:
            kwargs["tools"] = tools
        if tool_choice:
            kwargs["tool_choice"] = tool_choice
        if thinking_budget:
            kwargs["thinking"] = {"type": "enabled", "budget_tokens": thinking_budget}
            # Anthropic requires max_tokens to exceed the thinking budget.
            max_tokens = max(max_tokens, thinking_budget + 512)

        response = self._client.messages.create(
            model=self._model,
            max_tokens=max(1, max_tokens),
            messages=[{"role": "user", "content": prompt}],
            **kwargs,
        )
        text = "".join(block.text for block in response.content if getattr(block, "type", None) == "text")
        tool_call_count = sum(1 for block in response.content if getattr(block, "type", None) == "tool_use")
        reasoning_invoked = any(
            getattr(block, "type", None) in ("thinking", "redacted_thinking") for block in response.content
        )
        stop_reason = response.stop_reason or "unknown"
        return BackendResponse(
            output_text=text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            stop_reason=stop_reason,
            truncated=(stop_reason == "max_tokens"),
            tool_call_count=tool_call_count,
            reasoning_invoked=reasoning_invoked,
        )


class FakeBackend:
    """Deterministic in-memory backend for tests: truncates when the prompt's
    requested length would exceed max_tokens, using a fixed chars-per-token
    rate. Tool calls and reasoning are only ever reported when the caller
    actually offered tools / a thinking budget, mirroring the real API
    (a probe that never enables tools can never observe a tool call)."""

    def __init__(
        self,
        chars_per_token: float = 4.0,
        requested_tokens_per_task: dict[str, int] | None = None,
        tool_calls_per_task: dict[str, int] | None = None,
        reasoning_invoked_per_task: dict[str, bool] | None = None,
    ):
        self.chars_per_token = chars_per_token
        self.requested_tokens_per_task = requested_tokens_per_task or {}
        self.tool_calls_per_task = tool_calls_per_task or {}
        self.reasoning_invoked_per_task = reasoning_invoked_per_task or {}
        self.calls: list[dict] = []

    def complete(
        self,
        prompt: str,
        max_tokens: int,
        *,
        tools: list[dict] | None = None,
        tool_choice: dict | None = None,
        thinking_budget: int | None = None,
    ) -> BackendResponse:
        self.calls.append({"prompt": prompt, "max_tokens": max_tokens, "tools": tools, "thinking_budget": thinking_budget})
        requested = self.requested_tokens_per_task.get(prompt, 5000)
        produced = min(requested, max_tokens)
        truncated = produced >= max_tokens
        text = "x" * int(produced * self.chars_per_token)
        tool_call_count = self.tool_calls_per_task.get(prompt, 0) if tools else 0
        reasoning_invoked = self.reasoning_invoked_per_task.get(prompt, False) if thinking_budget else False
        return BackendResponse(
            output_text=text,
            input_tokens=max(1, len(prompt) // 4),
            output_tokens=produced,
            stop_reason="max_tokens" if truncated else "end_turn",
            truncated=truncated,
            tool_call_count=tool_call_count,
            reasoning_invoked=reasoning_invoked,
        )
