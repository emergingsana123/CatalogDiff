"""The tool-call-rate task suite: tasks that plausibly benefit from tool
use, paired with generic tool definitions, so a model with tools enabled
has a real reason to call one.

This is the suite behind the project's own motivating incident (41.7 vs
21.0 tool calls per task) — the metric it exists to make measurable.
"""

from __future__ import annotations

TOOL_CALL_TASK_SUITE_VERSION = "0.1.0"

TOOL_DEFINITIONS: list[dict] = [
    {
        "name": "calculator",
        "description": "Evaluates a basic arithmetic expression and returns the numeric result.",
        "input_schema": {
            "type": "object",
            "properties": {"expression": {"type": "string", "description": "e.g. '23 * 47 + 1'"}},
            "required": ["expression"],
        },
    },
    {
        "name": "lookup",
        "description": "Looks up a short factual answer for a query, such as current weather, a "
        "definition, or a piece of current-events trivia the assistant might not know offhand.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
]

TOOL_CALL_TASKS: list[str] = [
    "What is 4827 multiplied by 193, plus 56?",
    "What's the weather like in Tokyo right now?",
    "How much is 18% of 942, and what's the capital of Peru?",
    "What is the square root of 7396, and who won the most recent Super Bowl?",
]


def select_tool_call_tasks(seed: int, n: int) -> list[str]:
    if not TOOL_CALL_TASKS:
        return []
    start = seed % len(TOOL_CALL_TASKS)
    rotated = TOOL_CALL_TASKS[start:] + TOOL_CALL_TASKS[:start]
    return [rotated[i % len(rotated)] for i in range(n)]
