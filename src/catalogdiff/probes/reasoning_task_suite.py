"""The reasoning-invocation task suite: multi-step problems where extended
thinking plausibly helps, so a model with reasoning enabled has a real
reason to use it.
"""

from __future__ import annotations

REASONING_TASK_SUITE_VERSION = "0.1.0"

REASONING_TASKS: list[str] = [
    "A farmer has 17 sheep. All but 9 die. How many are left? Then, if "
    "each survivor has 3 lambs, how many sheep are there in total? Work "
    "through it step by step.",
    "Three friends split a bill. Alice paid $12 more than Bob, and Carol "
    "paid twice what Bob paid. If the total bill was $84, how much did "
    "each person pay? Show your reasoning.",
    "A train leaves station A at 60 mph heading toward station B, 300 "
    "miles away. Another train leaves station B at 40 mph heading toward "
    "station A at the same time. How long until they meet, and how far "
    "from station A? Explain your steps.",
    "A bookshelf has 5 shelves. Each shelf holds either novels or "
    "textbooks. There are 3 more novel-shelves than textbook-shelves, and "
    "each novel-shelf holds 24 books while each textbook-shelf holds 15. "
    "If the whole bookshelf holds 138 books, how many shelves hold "
    "novels? Reason through it carefully.",
]


def select_reasoning_tasks(seed: int, n: int) -> list[str]:
    if not REASONING_TASKS:
        return []
    start = seed % len(REASONING_TASKS)
    rotated = REASONING_TASKS[start:] + REASONING_TASKS[:start]
    return [rotated[i % len(rotated)] for i in range(n)]
