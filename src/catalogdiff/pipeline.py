"""Orchestrates the static pipeline (Workflow A) and the optional probe
pipeline (Workflow B) that the CLI, the Python API, and the benchmark all
share, so there is exactly one place that wires adapters -> differ ->
policy -> linker -> report together.
"""

from __future__ import annotations

from pathlib import Path

from catalogdiff.adapters import yaml_adapter
from catalogdiff.differ import diff as run_diff
from catalogdiff.linker import CausalFinding, run_linker
from catalogdiff.policy import Policy, Severity, apply as apply_policy, load as load_policy
from catalogdiff.probes import AnthropicBackend, ProbeCache, ProbeConfig, CostGuard
from catalogdiff.report import Report, build_report
from catalogdiff.schema.models import CanonicalProfile


def load_profile(path: str | Path) -> CanonicalProfile:
    return yaml_adapter.load(path)


def run_static(
    profile_a_path: str | Path,
    profile_b_path: str | Path,
    *,
    policy: Policy | None = None,
    fail_on: Severity | None = Severity.CRITICAL,
) -> Report:
    """Workflow A: adapters -> canonical -> differ -> severity -> report. Zero model calls."""
    policy = policy or load_policy()
    profile_a = load_profile(profile_a_path)
    profile_b = load_profile(profile_b_path)
    diffs = run_diff(profile_a, profile_b, tolerances=policy.tolerances)
    annotated = apply_policy(diffs, policy)
    return build_report(
        profile_a_source=str(profile_a_path),
        profile_b_source=str(profile_b_path),
        annotated_diffs=annotated,
        fail_on=fail_on,
    )


def run_with_probes(
    profile_a_path: str | Path,
    profile_b_path: str | Path,
    *,
    policy: Policy | None = None,
    fail_on: Severity | None = Severity.CRITICAL,
    probe_config: ProbeConfig | None = None,
) -> Report:
    """Workflow B: static pass, then the linker selects and runs probes for
    suspicious/unverifiable diffs, and the report leads with confirmed
    cause->effect findings."""
    policy = policy or load_policy()
    probe_config = probe_config or ProbeConfig()
    profile_a = load_profile(profile_a_path)
    profile_b = load_profile(profile_b_path)

    diffs = run_diff(profile_a, profile_b, tolerances=policy.tolerances)
    annotated = apply_policy(diffs, policy)

    backend = AnthropicBackend(model=probe_config.model)
    cache = ProbeCache(path=probe_config.cache_path)
    cost_guard = CostGuard(max_calls=probe_config.max_calls, max_cost_usd=probe_config.max_cost_usd)
    causal_findings: list[CausalFinding] = run_linker(diffs, profile_a, profile_b, backend, probe_config, cache, cost_guard)

    return build_report(
        profile_a_source=str(profile_a_path),
        profile_b_source=str(profile_b_path),
        annotated_diffs=annotated,
        causal_findings=causal_findings,
        fail_on=fail_on,
    )
