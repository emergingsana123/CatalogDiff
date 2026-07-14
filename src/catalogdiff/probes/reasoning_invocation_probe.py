"""The reasoning-invocation probe.

Static analysis can flag that two profiles declare different
reasoning.supported values; it cannot tell you whether that changes
whether the model actually reasons. This probe configures each real API
call exactly as each profile's config says to (request extended thinking
only if supported), runs the same reasoning-amenable task suite through
both, and bootstraps a confidence interval on the difference in
reasoning-invocation rate.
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
from catalogdiff.probes.reasoning_task_suite import (
    REASONING_TASK_SUITE_VERSION,
    select_reasoning_tasks,
)
from catalogdiff.probes.stats import bootstrap_diff_of_proportions
from catalogdiff.schema.models import CanonicalProfile, Reasoning

PROBE_NAME = "reasoning_invocation"
MAX_TOKENS_PER_CALL = 1024  # backend bumps this above the thinking budget when thinking is requested
REASONING_BUDGET_TOKENS = 2048

_UNRUNNABLE = object()


def _resolve_thinking_budget(reasoning: Reasoning, budget_tokens: int):
    """Returns the thinking budget to request for this profile's config, or
    _UNRUNNABLE if the config is too underspecified to enforce (which the
    probe treats as unrunnable, not guessed)."""
    if reasoning.supported is None:
        return _UNRUNNABLE
    return budget_tokens if reasoning.supported else None


def _run_side(
    profile: CanonicalProfile,
    thinking_budget: int | None,
    tasks: list[str],
    backend: ModelBackend,
    cache: ProbeCache,
    cost_guard: CostGuard,
    config: ProbeConfig,
) -> list[bool]:
    outcomes: list[bool] = []
    p_hash = profile_hash(profile)
    config_signature = thinking_budget or 0
    for run_index, task in enumerate(tasks):
        t_hash = task_hash(task)
        key = make_cache_key(p_hash, t_hash, config.seed, run_index, config_signature, config.model)
        cached = cache.get(key)
        if cached is not None:
            outcomes.append(cached["reasoning_invoked"])
            continue
        estimated_input_tokens = max(1, round(len(task) / CHARS_PER_TOKEN_ESTIMATE))
        estimated_output_tokens = (thinking_budget or 0) + MAX_TOKENS_PER_CALL
        estimated_cost = estimate_cost_usd(config.model, estimated_input_tokens, estimated_output_tokens)
        try:
            cost_guard.check_before_call(estimated_cost=estimated_cost)
        except CostGuardExceeded:
            break
        response = backend.complete(task, MAX_TOKENS_PER_CALL, thinking_budget=thinking_budget)
        actual_cost = estimate_cost_usd(config.model, response.input_tokens, response.output_tokens)
        cost_guard.record_call(actual_cost=actual_cost)
        cache.set(
            key,
            {
                "reasoning_invoked": response.reasoning_invoked,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "cost_usd": actual_cost,
            },
        )
        outcomes.append(response.reasoning_invoked)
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
    budget_a = _resolve_thinking_budget(profile_a.reasoning, REASONING_BUDGET_TOKENS)
    budget_b = _resolve_thinking_budget(profile_b.reasoning, REASONING_BUDGET_TOKENS)

    if budget_a is _UNRUNNABLE or budget_b is _UNRUNNABLE:
        return CausalFinding(
            cause_field=diff.path,
            cause_diff_outcome=diff.outcome.value,
            probe_name=PROBE_NAME,
            expected_effect="different reasoning-invocation rates under each side's reasoning config",
            observed_effect="not measured",
            confirmed=False,
            skipped=True,
            skip_reason="cannot determine whether reasoning is supported: reasoning.supported is unknown on at least one side",
        )

    tasks = select_reasoning_tasks(seed=config.seed, n=config.min_n)

    a_outcomes = _run_side(profile_a, budget_a, tasks, backend, cache, cost_guard, config)
    b_outcomes = _run_side(profile_b, budget_b, tasks, backend, cache, cost_guard, config)
    cache.save()

    if not a_outcomes or not b_outcomes:
        return CausalFinding(
            cause_field=diff.path,
            cause_diff_outcome=diff.outcome.value,
            probe_name=PROBE_NAME,
            expected_effect="different reasoning-invocation rates under each side's reasoning config",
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
            f"profile A (thinking_requested={bool(budget_a)}) and profile B (thinking_requested={bool(budget_b)}) "
            f"show different reasoning-invocation rates on the same task suite"
        ),
        observed_effect=(
            f"A invoked reasoning on {comparison.a_rate:.0%} of {comparison.a_n} tasks, B on "
            f"{comparison.b_rate:.0%} of {comparison.b_n} tasks "
            f"(diff={comparison.observed_diff:+.0%}, 95% CI=[{comparison.ci_low:+.0%}, {comparison.ci_high:+.0%}])"
        ),
        confirmed=confirmed,
        skipped=False,
        skip_reason=None if comparison.min_n_met else "sample size fell below min_n; finding is not conclusive",
        detail={
            "thinking_requested_a": bool(budget_a),
            "thinking_requested_b": bool(budget_b),
            "task_suite_version": REASONING_TASK_SUITE_VERSION,
            "cost_guard_cumulative_usd": round(cost_guard.cost_so_far, 6),
            **comparison.model_dump(),
        },
    )
