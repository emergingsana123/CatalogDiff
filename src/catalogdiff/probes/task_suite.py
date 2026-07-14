"""The truncation-boundary task suite.

A versioned, documented artifact on purpose (spec §4.5): the composition
of this suite biases what the probe measures, so it is not an afterthought
tucked inside the probe function.

v0.1.0 asked for "as long as possible" output. Live testing against a real
model showed that this saturates *both* candidate budgets whenever they're
both reasonably large: with an 8192-token budget on one side, "write as
long as possible" pushed the model to hit that ceiling ~88% of the time
too, compressing the truncation-rate gap the probe exists to detect down
into statistical noise (12%, 95% CI crossing zero) even though the two
budgets differed by 4x.

v0.2.0 fixes this: instead of asking for maximum length, each task asks
for a *target* word count computed from the two candidate budgets being
compared — the geometric mean, in token-space, converted to words. That
target sits proportionally between the two budgets even when they differ
by a large multiplicative factor (exactly the shape of the bytes-vs-tokens
bug class), so the smaller budget should reliably truncate a natural
completion and the larger one reliably shouldn't.
"""

from __future__ import annotations

TRUNCATION_BOUNDARY_SUITE_VERSION = "0.2.0"

# Anthropic's own rule of thumb (pricing docs FAQ): ~4 characters, or
# ~0.75 words, per token.
WORDS_PER_TOKEN = 0.75

_TOPICS: list[str] = [
    "how TCP congestion control works, covering slow start, congestion "
    "avoidance, fast retransmit, and fast recovery",
    "a short story about a lighthouse keeper on a remote island who "
    "discovers something unusual washed up on the shore",
    "the history of the Roman Empire's economic policy from the reign of "
    "Augustus through the Crisis of the Third Century",
    "how a modern CPU out-of-order execution pipeline works, including "
    "reservation stations, reorder buffers, and branch prediction",
]

_MIN_TARGET_WORDS = 50


def target_words_for_budgets(budget_a_tokens: int, budget_b_tokens: int) -> int:
    """A natural-completion-length target, in words, calibrated to sit
    between two candidate token budgets so the smaller one reliably
    truncates and the larger one reliably doesn't.

    Uses the geometric mean in token-space rather than the arithmetic
    mean: it sits proportionally between the two budgets even when they
    differ by a large multiplicative factor (e.g. 2048 vs 8192 — the
    arithmetic mean, 5120, is much closer to the larger budget in
    relative terms; the geometric mean, 4096, is exactly 2x from each).
    """
    lo, hi = sorted((budget_a_tokens, budget_b_tokens))
    if lo <= 0:
        lo = 1
    target_tokens = (lo * hi) ** 0.5
    return max(_MIN_TARGET_WORDS, round(target_tokens * WORDS_PER_TOKEN))


def build_suite(budget_a_tokens: int, budget_b_tokens: int) -> list[str]:
    target_words = target_words_for_budgets(budget_a_tokens, budget_b_tokens)
    return [
        f"Write a detailed explanation of {topic}. Aim for approximately "
        f"{target_words} words — please don't go far over or under that target."
        for topic in _TOPICS
    ]


def select_tasks(seed: int, n: int, budget_a_tokens: int, budget_b_tokens: int) -> list[str]:
    """Deterministically select n tasks for a given seed, cycling through
    the suite if n exceeds its length. Task wording depends on the pair of
    budgets being compared, per the calibration above."""
    suite = build_suite(budget_a_tokens, budget_b_tokens)
    if not suite:
        return []
    start = seed % len(suite)
    rotated = suite[start:] + suite[:start]
    return [rotated[i % len(rotated)] for i in range(n)]
