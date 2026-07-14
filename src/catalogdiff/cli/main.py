"""catalogdiff CLI. Static-only by default; --probe opts into model calls."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from catalogdiff.pipeline import run_static, run_with_probes
from catalogdiff.policy import Severity
from catalogdiff.policy import load as load_policy
from catalogdiff.probes import ProbeConfig
from catalogdiff.probes.errors import CostGuardExceeded, CredentialsMissingError
from catalogdiff.report import EXIT_ERROR
from catalogdiff.schema.errors import CatalogDiffError


@click.group()
@click.version_option(package_name="catalogdiff")
def cli() -> None:
    """CatalogDiff: compares two model-catalog profiles and reports whether
    they would make the same model behave differently in production."""


@cli.command()
@click.argument("profile_a", type=click.Path(exists=True, dir_okay=False))
@click.argument("profile_b", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--fail-on",
    type=click.Choice([s.value for s in Severity]),
    default="critical",
    show_default=True,
    help="Exit non-zero if any finding is at or above this severity.",
)
@click.option(
    "--probe",
    is_flag=True,
    default=False,
    help="Also run the behavioral probe engine for suspicious/unverifiable diffs. Makes real model calls; requires ANTHROPIC_API_KEY.",
)
@click.option("--policy", "policy_path", type=click.Path(exists=True, dir_okay=False), default=None, help="Path to a severity_policy.yaml overriding the defaults.")
@click.option("--format", "output_format", type=click.Choice(["md", "json"]), default="md", show_default=True)
@click.option("--out", type=click.Path(dir_okay=False), default=None, help="Write the report to this path instead of stdout.")
@click.option("--max-calls", type=int, default=None, help="Override the probe engine's call ceiling.")
@click.option("--max-cost", type=float, default=None, help="Override the probe engine's cost ceiling in USD.")
@click.option("--seed", type=int, default=0, show_default=True, help="Seed for probe task selection and bootstrap statistics.")
def diff(
    profile_a: str,
    profile_b: str,
    fail_on: str,
    probe: bool,
    policy_path: str | None,
    output_format: str,
    out: str | None,
    max_calls: int | None,
    max_cost: float | None,
    seed: int,
) -> None:
    """Compare PROFILE_A and PROFILE_B and report divergences.

    Static analysis only by default (zero model calls, deterministic).
    Pass --probe to additionally confirm suspicious/unverifiable diffs with
    targeted behavioral probes.
    """
    try:
        policy = load_policy(policy_path)
        severity = Severity(fail_on)

        if probe:
            probe_config = ProbeConfig(seed=seed)
            if max_calls is not None:
                probe_config.max_calls = max_calls
            if max_cost is not None:
                probe_config.max_cost_usd = max_cost
            report = run_with_probes(profile_a, profile_b, policy=policy, fail_on=severity, probe_config=probe_config)
        else:
            report = run_static(profile_a, profile_b, policy=policy, fail_on=severity)
    except (CredentialsMissingError, CostGuardExceeded, CatalogDiffError) as e:
        click.echo(str(e), err=True)
        sys.exit(EXIT_ERROR)

    output = report.human_md if output_format == "md" else json.dumps(report.machine_json, indent=2)
    if out:
        Path(out).write_text(output)
    else:
        click.echo(output)
    sys.exit(report.exit_code)


@cli.command()
@click.option("--format", "output_format", type=click.Choice(["md", "json"]), default="md", show_default=True)
@click.option("--out", type=click.Path(dir_okay=False), default=None, help="Write the benchmark report to this path instead of stdout.")
@click.option("--min-recall", type=float, default=None, help="Fail (non-zero exit) if overall recall drops below this fraction.")
@click.option("--max-fp-rate", type=float, default=None, help="Fail (non-zero exit) if the false-positive rate exceeds this fraction.")
def benchmark(output_format: str, out: str | None, min_recall: float | None, max_fp_rate: float | None) -> None:
    """Run the synthetic + real regression suite and report recall/false-positive rate."""
    from catalogdiff.benchmark import run_benchmark

    result = run_benchmark()
    output = result.to_markdown() if output_format == "md" else json.dumps(result.to_json(), indent=2)
    if out:
        Path(out).write_text(output)
    else:
        click.echo(output)

    exit_code = 0
    if min_recall is not None and result.overall_recall < min_recall:
        exit_code = EXIT_ERROR
    if max_fp_rate is not None and result.false_positive_rate > max_fp_rate:
        exit_code = EXIT_ERROR
    sys.exit(exit_code)


if __name__ == "__main__":
    cli()
