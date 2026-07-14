"""The tool-call-rate probe.

Static analysis can flag that two profiles declare different tool-calling
config (enabled, tool_choice_default, parallel_tool_calls); it cannot tell
you how much that actually changes agent behavior. This probe resolves
that the same way the truncation probe does: it configures each real API
call exactly as each profile's config says to (offer tools only if
enabled, with the declared tool_choice), runs the same tool-amenable task
suite through both, and bootstraps a confidence interval on the
difference in tool-calls-per-task. This is the metric behind the
project's own motivating incident — 41.7 vs 21.0 tool calls per task.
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
from catalogdiff.probes.stats import bootstrap_diff_of_means
from catalogdiff.probes.tool_call_task_suite import (
    TOOL_CALL_TASK_SUITE_VERSION,
    TOOL_DEFINITIONS,
    select_tool_call_tasks,
)
from catalogdiff.schema.models import CanonicalProfile, ToolCalling, ToolChoiceDefault

PROBE_NAME = "tool_call_rate"
MAX_TOKENS_PER_CALL = 1024  # these tasks are short factual/arithmetic questions; no long output expected

_TOOL_CHOICE_MAP = {
    ToolChoiceDefault.AUTO: {"type": "auto"},
    ToolChoiceDefault.REQUIRED: {"type": "any"},
    ToolChoiceDefault.NONE: {"type": "none"},
    ToolChoiceDefault.UNKNOWN: None,
}


def _resolve_call_config(tool_calling: ToolCalling) -> tuple[list[dict] | None, dict | None] | None:
    """Returns (tools, tool_choice) to pass to the API for this profile's
    config, or None if the config is too underspecified to enforce (which
    the probe treats as unrunnable, not guessed)."""
    if tool_calling.enabled is None:
        return None
    if not tool_calling.enabled:
        return None, None  # tools deliberately withheld: this side can never call one
    return TOOL_DEFINITIONS, _TOOL_CHOICE_MAP[tool_calling.tool_choice_default]


def _run_side(
    profile: CanonicalProfile,
    tools: list[dict] | None,
    tool_choice: dict | None,
    tasks: list[str],
    backend: ModelBackend,
    cache: ProbeCache,
    cost_guard: CostGuard,
    config: ProbeConfig,
) -> list[int]:
    outcomes: list[int] = []
    p_hash = profile_hash(profile)
    # Reuse the (profile, task, seed, run_index, X, model) cache key shape;
    # X here discriminates "tools offered" from "tools withheld" the same
    # way it discriminates token budgets for the truncation probe.
    config_signature = MAX_TOKENS_PER_CALL if tools else 0
    for run_index, task in enumerate(tasks):
        t_hash = task_hash(task)
        key = make_cache_key(p_hash, t_hash, config.seed, run_index, config_signature, config.model)
        cached = cache.get(key)
        if cached is not None:
            outcomes.append(cached["tool_call_count"])
            continue
        estimated_input_tokens = max(1, round(len(task) / CHARS_PER_TOKEN_ESTIMATE)) + 200  # + rough tool-schema overhead
        estimated_cost = estimate_cost_usd(config.model, estimated_input_tokens, MAX_TOKENS_PER_CALL)
        try:
            cost_guard.check_before_call(estimated_cost=estimated_cost)
        except CostGuardExceeded:
            break
        response = backend.complete(task, MAX_TOKENS_PER_CALL, tools=tools, tool_choice=tool_choice)
        actual_cost = estimate_cost_usd(config.model, response.input_tokens, response.output_tokens)
        cost_guard.record_call(actual_cost=actual_cost)
        cache.set(
            key,
            {
                "tool_call_count": response.tool_call_count,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "cost_usd": actual_cost,
            },
        )
        outcomes.append(response.tool_call_count)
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
    config_a = _resolve_call_config(profile_a.tool_calling)
    config_b = _resolve_call_config(profile_b.tool_calling)

    if config_a is None or config_b is None:
        return CausalFinding(
            cause_field=diff.path,
            cause_diff_outcome=diff.outcome.value,
            probe_name=PROBE_NAME,
            expected_effect="different tool-calls-per-task distributions under each side's tool_calling config",
            observed_effect="not measured",
            confirmed=False,
            skipped=True,
            skip_reason="cannot determine whether tools are enabled: tool_calling.enabled is unknown on at least one side",
        )

    tools_a, tool_choice_a = config_a
    tools_b, tool_choice_b = config_b

    tasks = select_tool_call_tasks(seed=config.seed, n=config.min_n)

    a_outcomes = _run_side(profile_a, tools_a, tool_choice_a, tasks, backend, cache, cost_guard, config)
    b_outcomes = _run_side(profile_b, tools_b, tool_choice_b, tasks, backend, cache, cost_guard, config)
    cache.save()

    if not a_outcomes or not b_outcomes:
        return CausalFinding(
            cause_field=diff.path,
            cause_diff_outcome=diff.outcome.value,
            probe_name=PROBE_NAME,
            expected_effect="different tool-calls-per-task distributions under each side's tool_calling config",
            observed_effect="not measured",
            confirmed=False,
            skipped=True,
            skip_reason="cost guard exhausted before any samples were collected on one side",
            detail={"cost_guard_cumulative_usd": round(cost_guard.cost_so_far, 6)},
        )

    comparison = bootstrap_diff_of_means(
        [float(x) for x in a_outcomes], [float(x) for x in b_outcomes],
        min_n=config.min_n, n_bootstrap=config.n_bootstrap, seed=config.seed,
    )
    confirmed = comparison.significant and comparison.min_n_met

    return CausalFinding(
        cause_field=diff.path,
        cause_diff_outcome=diff.outcome.value,
        probe_name=PROBE_NAME,
        expected_effect=(
            f"profile A (tools_offered={bool(tools_a)}) and profile B (tools_offered={bool(tools_b)}) "
            f"show different tool-calls-per-task rates on the same task suite"
        ),
        observed_effect=(
            f"A called tools {comparison.a_mean:.2f}/task over {comparison.a_n} tasks, B called tools "
            f"{comparison.b_mean:.2f}/task over {comparison.b_n} tasks "
            f"(diff={comparison.observed_diff:+.2f}, 95% CI=[{comparison.ci_low:+.2f}, {comparison.ci_high:+.2f}])"
        ),
        confirmed=confirmed,
        skipped=False,
        skip_reason=None if comparison.min_n_met else "sample size fell below min_n; finding is not conclusive",
        detail={
            "tools_offered_a": bool(tools_a),
            "tools_offered_b": bool(tools_b),
            "task_suite_version": TOOL_CALL_TASK_SUITE_VERSION,
            "cost_guard_cumulative_usd": round(cost_guard.cost_so_far, 6),
            **comparison.model_dump(),
        },
    )
