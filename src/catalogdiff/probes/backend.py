"""Model backends the probe engine can call.

A ModelBackend is the only place a credential or a real API call exists.
Everything above it (probes, linker, stats) is backend-agnostic so tests
can inject a FakeBackend and never touch the network or a key.
"""

from __future__ import annotations

import os
from typing import Protocol

from pydantic import BaseModel

from catalogdiff.probes.errors import CredentialsMissingError


class BackendResponse(BaseModel):
    output_text: str
    output_tokens: int
    stop_reason: str
    truncated: bool


class ModelBackend(Protocol):
    def complete(self, prompt: str, max_tokens: int) -> BackendResponse: ...


class AnthropicBackend:
    """Calls the Anthropic Messages API. Requires ANTHROPIC_API_KEY in the environment."""

    ENV_VAR = "ANTHROPIC_API_KEY"

    def __init__(self, model: str):
        api_key = os.environ.get(self.ENV_VAR)
        if not api_key:
            raise CredentialsMissingError(self.ENV_VAR)
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    def complete(self, prompt: str, max_tokens: int) -> BackendResponse:
        response = self._client.messages.create(
            model=self._model,
            max_tokens=max(1, max_tokens),
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in response.content if hasattr(block, "text"))
        stop_reason = response.stop_reason or "unknown"
        return BackendResponse(
            output_text=text,
            output_tokens=response.usage.output_tokens,
            stop_reason=stop_reason,
            truncated=(stop_reason == "max_tokens"),
        )


class FakeBackend:
    """Deterministic in-memory backend for tests: truncates when the prompt's
    requested length would exceed max_tokens, using a fixed chars-per-token rate."""

    def __init__(self, chars_per_token: float = 4.0, requested_tokens_per_task: dict[str, int] | None = None):
        self.chars_per_token = chars_per_token
        self.requested_tokens_per_task = requested_tokens_per_task or {}
        self.calls: list[tuple[str, int]] = []

    def complete(self, prompt: str, max_tokens: int) -> BackendResponse:
        self.calls.append((prompt, max_tokens))
        requested = self.requested_tokens_per_task.get(prompt, 5000)
        produced = min(requested, max_tokens)
        truncated = produced >= max_tokens
        text = "x" * int(produced * self.chars_per_token)
        return BackendResponse(
            output_text=text,
            output_tokens=produced,
            stop_reason="max_tokens" if truncated else "end_turn",
            truncated=truncated,
        )
