"""Base profile template shared by the synthetic benchmark cases.

Every case starts from an identical deep copy of BASE_PROFILE for both
sides, then mutates exactly one field on one side — so the ground truth
for each case (which field, which outcome) is unambiguous.
"""

from __future__ import annotations

import copy
from typing import Any

BASE_PROFILE: dict[str, Any] = {
    "model": {
        "name": "gpt-5.5",
        "version": "2026-01-01",
        "endpoint": "https://a.example.com",
        "provider": "azure",
        "tokenizer_id": "cl100k_base",
        "deployment_hash": "hash-a",
    },
    "limits": {
        "max_input": {"value": 128000, "unit": "tokens", "tokenizer_id": "cl100k_base"},
        "max_output": {"value": 8192, "unit": "tokens", "tokenizer_id": "cl100k_base"},
        "context_window": {"value": 200000, "unit": "tokens", "tokenizer_id": "cl100k_base"},
    },
    "truncation": {"unit": "tokens", "tokenizer_id": "cl100k_base", "boundary_behavior": "hard_cut"},
    "tool_calling": {
        "enabled": True,
        "max_tools": 128,
        "parallel_tool_calls": True,
        "tool_choice_default": "auto",
        "format": "openai",
    },
    "reasoning": {
        "supported": True,
        "mode": "extended_thinking",
        "budget": {"value": 32000, "unit": "tokens", "tokenizer_id": "cl100k_base"},
        "exposed": False,
    },
    "sampling_defaults": {
        "temperature": 1.0,
        "top_p": 1.0,
        "top_k": None,
        "frequency_penalty": 0,
        "presence_penalty": 0,
    },
    "capabilities": {"streaming": True, "json_mode": True, "vision": False, "function_calling": True},
}


def _deep_set(d: dict, dotted_path: str, value: Any) -> None:
    parts = dotted_path.split(".")
    cur = d
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value


def _deep_delete(d: dict, dotted_path: str) -> None:
    parts = dotted_path.split(".")
    cur = d
    for p in parts[:-1]:
        cur = cur.get(p, {})
    cur.pop(parts[-1], None)


def make_pair(
    overrides_a: dict[str, Any] | None = None,
    overrides_b: dict[str, Any] | None = None,
    deletes_b: list[str] | None = None,
) -> tuple[dict, dict]:
    """Build a (profile_a, profile_b) dict pair from BASE_PROFILE.

    overrides_* are {dotted.path: value}; deletes_b removes keys entirely
    (used to simulate a field that's absent rather than merely different).
    """
    a = copy.deepcopy(BASE_PROFILE)
    b = copy.deepcopy(BASE_PROFILE)
    for path, value in (overrides_a or {}).items():
        _deep_set(a, path, value)
    for path, value in (overrides_b or {}).items():
        _deep_set(b, path, value)
    for path in deletes_b or []:
        _deep_delete(b, path)
    return a, b
