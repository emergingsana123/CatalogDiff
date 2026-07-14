"""The truncation-unit boundary probe — the Phase 2 cause->effect slice.

Static analysis can flag that two profiles declare the same numeric
max_output under different (or unknown) units; it cannot tell you whether
that actually changes model behavior. This probe resolves that: it
converts each side's declared limit into a candidate token budget under
its own claimed unit, sends the *same* long-output task suite through
each budget, and measures whether one side truncates far more often than
the other. A confirmed finding is the tool's headline claim made real:
"this field diverged, and here is the measured behavioral delta it
produces."
"""

from __future__ import annotations

from catalogdiff.differ.types import FieldDiff
from catalogdiff.linker.models import CausalFinding
from catalogdiff.probes.backend import ModelBackend
from catalogdiff.probes.cache import ProbeCache, make_cache_key, profile_hash, task_hash
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.cost_guard import CostGuard
from catalogdiff.probes.errors import CostGuardExceeded
from catalogdiff.probes.pricing import CHARS_PER_TOKEN_ESTIMATE, estimate_cost_usd
from catalogdiff.probes.stats import bootstrap_diff_of_proportions
from catalogdiff.probes.task_suite import TRUNCATION_BOUNDARY_SUITE_VERSION, select_tasks
from catalogdiff.schema.models import CanonicalProfile, TypedQuantity, Unit

PROBE_NAME = "truncation_unit_boundary"
PROBE_MAX_TOKENS_CAP = 16384  # safety cap on a single probe call's max_tokens, independent of --max-cost/--max-calls


def estimate_token_budget(quantity: TypedQuantity | None, config: ProbeConfig) -> int | None:
    """Convert a declared limit into a token budget under its own claimed unit.
    Returns None if the unit is unknown — there is nothing to convert."""
    if quantity is None or quantity.unit == Unit.UNKNOWN:
        return None
    if quantity.unit == Unit.TOKENS:
        raw = quantity.value
    elif quantity.unit == Unit.BYTES:
        raw = quantity.value / config.avg_bytes_per_token
    elif quantity.unit == Unit.CHARS:
        raw = quantity.value / config.avg_chars_per_token
    else:
        return None
    return max(1, min(PROBE_MAX_TOKENS_CAP, round(raw)))


def _run_side(
    label: str,
    profile: CanonicalProfile,
    token_budget: int,
    tasks: list[str],
    backend: ModelBackend,
    cache: ProbeCache,
    cost_guard: CostGuard,
    config: ProbeConfig,
) -> list[bool]:
    outcomes: list[bool] = []
    p_hash = profile_hash(profile)
    for run_index, task in enumerate(tasks):
        t_hash = task_hash(task)
        key = make_cache_key(p_hash, t_hash, config.seed, run_index, token_budget, config.model)
        cached = cache.get(key)
        if cached is not None:
            outcomes.append(cached["truncated"])
            continue
        # Worst-case estimate before the call: we don't know the real output
        # length yet, so price it as if the call produces the full max_tokens.
        estimated_input_tokens = max(1, round(len(task) / CHARS_PER_TOKEN_ESTIMATE))
        estimated_cost = estimate_cost_usd(config.model, estimated_input_tokens, token_budget)
        try:
            cost_guard.check_before_call(estimated_cost=estimated_cost)
        except CostGuardExceeded:
            break
        response = backend.complete(task, token_budget)
        actual_cost = estimate_cost_usd(config.model, response.input_tokens, response.output_tokens)
        cost_guard.record_call(actual_cost=actual_cost)
        cache.set(
            key,
            {
                "truncated": response.truncated,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "stop_reason": response.stop_reason,
                "cost_usd": actual_cost,
            },
        )
        outcomes.append(response.truncated)
    return outcomes


def run(
    diff: FieldDiff,
    profile_a: CanonicalProfile,
    profile_b: CanonicalProfile,
    backend: ModelBackend,
    config: ProbeConfig,
    cache: ProbeCache,
    cost_guard: CostGuard,
) -> CausalFinding:
    quantity_a = profile_a.limits.max_output
    quantity_b = profile_b.limits.max_output

    budget_a = estimate_token_budget(quantity_a, config)
    budget_b = estimate_token_budget(quantity_b, config)

    if budget_a is None or budget_b is None:
        return CausalFinding(
            cause_field=diff.path,
            cause_diff_outcome=diff.outcome.value,
            probe_name=PROBE_NAME,
            expected_effect="different truncation-rate distributions under each side's candidate token budget",
            observed_effect="not measured",
            confirmed=False,
            skipped=True,
            skip_reason="cannot derive a token budget: limits.max_output unit is unknown on at least one side",
        )

    tasks = select_tasks(seed=config.seed, n=config.min_n, budget_a_tokens=budget_a, budget_b_tokens=budget_b)

    a_outcomes = _run_side("a", profile_a, budget_a, tasks, backend, cache, cost_guard, config)
    b_outcomes = _run_side("b", profile_b, budget_b, tasks, backend, cache, cost_guard, config)
    cache.save()

    if not a_outcomes or not b_outcomes:
        return CausalFinding(
            cause_field=diff.path,
            cause_diff_outcome=diff.outcome.value,
            probe_name=PROBE_NAME,
            expected_effect="different truncation-rate distributions under each side's candidate token budget",
            observed_effect="not measured",
            confirmed=False,
            skipped=True,
            skip_reason="cost guard exhausted before any samples were collected on one side",
            detail={"cost_guard_cumulative_usd": round(cost_guard.cost_so_far, 6)},
        )

    comparison = bootstrap_diff_of_proportions(
        a_outcomes, b_outcomes, min_n=config.min_n, n_bootstrap=config.n_bootstrap, seed=config.seed
    )
    confirmed = comparison.significant and comparison.min_n_met

    return CausalFinding(
        cause_field=diff.path,
        cause_diff_outcome=diff.outcome.value,
        probe_name=PROBE_NAME,
        expected_effect=(
            f"profile A (candidate budget ~{budget_a} tokens) and profile B (candidate budget "
            f"~{budget_b} tokens) show different truncation rates on the same task suite"
        ),
        observed_effect=(
            f"A truncated {comparison.a_rate:.0%} of {comparison.a_n} tasks, B truncated "
            f"{comparison.b_rate:.0%} of {comparison.b_n} tasks "
            f"(diff={comparison.observed_diff:+.0%}, 95% CI=[{comparison.ci_low:+.0%}, {comparison.ci_high:+.0%}])"
        ),
        confirmed=confirmed,
        skipped=False,
        skip_reason=None if comparison.min_n_met else "sample size fell below min_n; finding is not conclusive",
        detail={
            "budget_a_tokens": budget_a,
            "budget_b_tokens": budget_b,
            "task_suite_version": TRUNCATION_BOUNDARY_SUITE_VERSION,
            "cost_guard_cumulative_usd": round(cost_guard.cost_so_far, 6),
            **comparison.model_dump(),
        },
    )
