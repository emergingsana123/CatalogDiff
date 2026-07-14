"""Statistics for comparing two behavioral samples.

Measuring tool-call rate or truncation incidence is a statement about a
distribution over a task suite, not a single number, so a raw "41.7 vs
21.0" gap needs a significance test behind it before CatalogDiff asserts
it's real. This module implements a bootstrap difference-of-proportions
test: resample each side with replacement, build a CI on the difference,
and call it significant only if that CI excludes zero.
"""

from __future__ import annotations

import random

from pydantic import BaseModel


class ProportionComparison(BaseModel):
    a_n: int
    b_n: int
    a_rate: float
    b_rate: float
    observed_diff: float
    ci_low: float
    ci_high: float
    significant: bool
    n_bootstrap: int
    min_n_met: bool


class MeanComparison(BaseModel):
    a_n: int
    b_n: int
    a_mean: float
    b_mean: float
    observed_diff: float
    ci_low: float
    ci_high: float
    significant: bool
    n_bootstrap: int
    min_n_met: bool


def bootstrap_diff_of_proportions(
    a_outcomes: list[bool],
    b_outcomes: list[bool],
    *,
    min_n: int,
    n_bootstrap: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> ProportionComparison:
    if not a_outcomes or not b_outcomes:
        raise ValueError("both samples must be non-empty")

    rng = random.Random(seed)
    a_rate = sum(a_outcomes) / len(a_outcomes)
    b_rate = sum(b_outcomes) / len(b_outcomes)
    observed_diff = a_rate - b_rate

    diffs = []
    for _ in range(n_bootstrap):
        sa = [rng.choice(a_outcomes) for _ in a_outcomes]
        sb = [rng.choice(b_outcomes) for _ in b_outcomes]
        diffs.append(sum(sa) / len(sa) - sum(sb) / len(sb))
    diffs.sort()

    lo_idx = int((alpha / 2) * n_bootstrap)
    hi_idx = min(n_bootstrap - 1, int((1 - alpha / 2) * n_bootstrap))
    ci_low, ci_high = diffs[lo_idx], diffs[hi_idx]
    significant = not (ci_low <= 0 <= ci_high)

    return ProportionComparison(
        a_n=len(a_outcomes),
        b_n=len(b_outcomes),
        a_rate=a_rate,
        b_rate=b_rate,
        observed_diff=observed_diff,
        ci_low=ci_low,
        ci_high=ci_high,
        significant=significant,
        n_bootstrap=n_bootstrap,
        min_n_met=(len(a_outcomes) >= min_n and len(b_outcomes) >= min_n),
    )


def bootstrap_diff_of_means(
    a_values: list[float],
    b_values: list[float],
    *,
    min_n: int,
    n_bootstrap: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> MeanComparison:
    """Same bootstrap logic as bootstrap_diff_of_proportions, for a
    continuous per-task metric (e.g. tool-calls-per-task) rather than a
    binary one (e.g. truncated-or-not). This is the statistic the
    motivating incident is actually stated in: "41.7 vs 21.0 tool calls
    per task" is a difference of means, not a difference of proportions."""
    if not a_values or not b_values:
        raise ValueError("both samples must be non-empty")

    rng = random.Random(seed)
    a_mean = sum(a_values) / len(a_values)
    b_mean = sum(b_values) / len(b_values)
    observed_diff = a_mean - b_mean

    diffs = []
    for _ in range(n_bootstrap):
        sa = [rng.choice(a_values) for _ in a_values]
        sb = [rng.choice(b_values) for _ in b_values]
        diffs.append(sum(sa) / len(sa) - sum(sb) / len(sb))
    diffs.sort()

    lo_idx = int((alpha / 2) * n_bootstrap)
    hi_idx = min(n_bootstrap - 1, int((1 - alpha / 2) * n_bootstrap))
    ci_low, ci_high = diffs[lo_idx], diffs[hi_idx]
    significant = not (ci_low <= 0 <= ci_high)

    return MeanComparison(
        a_n=len(a_values),
        b_n=len(b_values),
        a_mean=a_mean,
        b_mean=b_mean,
        observed_diff=observed_diff,
        ci_low=ci_low,
        ci_high=ci_high,
        significant=significant,
        n_bootstrap=n_bootstrap,
        min_n_met=(len(a_values) >= min_n and len(b_values) >= min_n),
    )
