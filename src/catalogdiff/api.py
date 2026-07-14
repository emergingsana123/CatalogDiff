"""The thin Python API: `catalogdiff.run(a, b, options)` for embedding in other tools."""

from __future__ import annotations

from pathlib import Path

from catalogdiff.pipeline import run_static, run_with_probes
from catalogdiff.policy import Policy, Severity
from catalogdiff.policy import load as load_policy
from catalogdiff.probes import ProbeConfig
from catalogdiff.report import Report


def run(
    profile_a: str | Path,
    profile_b: str | Path,
    *,
    probe: bool = False,
    fail_on: str | Severity | None = Severity.CRITICAL,
    policy: Policy | None = None,
    policy_path: str | Path | None = None,
    probe_config: ProbeConfig | None = None,
) -> Report:
    """Static-only by default; pass probe=True to also run the behavioral
    probe engine (makes real model calls, requires credentials)."""
    if policy is None:
        policy = load_policy(policy_path)
    severity = Severity(fail_on) if isinstance(fail_on, str) else fail_on

    if probe:
        return run_with_probes(profile_a, profile_b, policy=policy, fail_on=severity, probe_config=probe_config)
    return run_static(profile_a, profile_b, policy=policy, fail_on=severity)
