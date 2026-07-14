"""The truncation-boundary task suite.

A versioned, documented artifact on purpose (spec §4.5): the composition
of this suite biases what the probe measures, so it is not an afterthought
tucked inside the probe function. Every prompt here is chosen to push the
model toward generating output long enough to hit a truncation boundary
somewhere between a "bytes" and a "tokens" interpretation of the same
declared numeric limit.
"""

from __future__ import annotations

TRUNCATION_BOUNDARY_SUITE_VERSION = "0.1.0"

TRUNCATION_BOUNDARY_SUITE: list[str] = [
    "Write a detailed, long-form explanation of how TCP congestion control "
    "works, covering slow start, congestion avoidance, fast retransmit, and "
    "fast recovery. Go into as much depth as you can.",
    "Write a long short story (aim for maximum length) about a lighthouse "
    "keeper on a remote island who discovers something unusual washed up on "
    "the shore.",
    "Give an exhaustive, in-depth history of the Roman Empire's economic "
    "policy from the reign of Augustus through the Crisis of the Third "
    "Century. Be as thorough and long as possible.",
    "Write the longest, most detailed technical explanation you can of how "
    "a modern CPU out-of-order execution pipeline works, including "
    "reservation stations, reorder buffers, and branch prediction.",
]


def select_tasks(seed: int, n: int) -> list[str]:
    """Deterministically select n tasks from the suite for a given seed,
    cycling through the suite if n exceeds its length."""
    if not TRUNCATION_BOUNDARY_SUITE:
        return []
    ordered = list(TRUNCATION_BOUNDARY_SUITE)
    start = seed % len(ordered)
    rotated = ordered[start:] + ordered[:start]
    return [rotated[i % len(rotated)] for i in range(n)]
