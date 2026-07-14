"""Builds the human report, machine JSON, and CI exit code from one run's findings.

Both audiences (a pipeline gating on exit code + JSON, a human reading the
report) come from the same underlying data so they can never disagree.
Report leads with confirmed cause->effect findings, then critical,
warning, unverifiable, cosmetic, per the project spec.
"""

from __future__ import annotations

from datetime import datetime, timezone

from catalogdiff import __version__ as catalogdiff_version
from catalogdiff.linker.models import CausalFinding
from catalogdiff.policy.models import AnnotatedDiff, Severity
from catalogdiff.report.models import EXIT_GATE_FAILED, EXIT_OK, REPORT_SCHEMA_VERSION, Report
from catalogdiff.report.severity_order import DISPLAY_ORDER, SEVERITY_RANK


def compute_exit_code(annotated_diffs: list[AnnotatedDiff], fail_on: Severity | None) -> int:
    if fail_on is None:
        return EXIT_OK
    threshold = SEVERITY_RANK[fail_on]
    for ad in annotated_diffs:
        if ad.severity is not None and SEVERITY_RANK[ad.severity] >= threshold:
            return EXIT_GATE_FAILED
    return EXIT_OK


def _finding_json(ad: AnnotatedDiff) -> dict:
    return {
        "path": ad.path,
        "outcome": ad.outcome.value,
        "severity": ad.severity.value if ad.severity else None,
        "policy_rule": ad.policy_rule,
        "a_value": ad.field_diff.a_value,
        "b_value": ad.field_diff.b_value,
        "rationale": ad.field_diff.rationale,
    }


def build_report(
    *,
    profile_a_source: str,
    profile_b_source: str,
    annotated_diffs: list[AnnotatedDiff],
    causal_findings: list[CausalFinding] | None = None,
    fail_on: Severity | None = Severity.CRITICAL,
) -> Report:
    causal_findings = causal_findings or []
    exit_code = compute_exit_code(annotated_diffs, fail_on)

    by_severity: dict[Severity, list[AnnotatedDiff]] = {s: [] for s in DISPLAY_ORDER}
    for ad in annotated_diffs:
        if ad.severity is not None:
            by_severity[ad.severity].append(ad)

    summary = {s.value: len(by_severity[s]) for s in DISPLAY_ORDER}
    summary["confirmed_causal_findings"] = sum(1 for f in causal_findings if f.confirmed)

    # cost_guard_cumulative_usd is a running total shared across every probe
    # in this linker run, so the highest value seen across findings is the
    # total real spend for the whole --probe invocation.
    probe_cost_usd = max(
        (f.detail.get("cost_guard_cumulative_usd", 0.0) for f in causal_findings), default=None
    )

    machine_json = {
        "report_schema_version": REPORT_SCHEMA_VERSION,
        "catalogdiff_version": catalogdiff_version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profile_a_source": profile_a_source,
        "profile_b_source": profile_b_source,
        "fail_on": fail_on.value if fail_on else None,
        "exit_code": exit_code,
        "probe_cost_usd": probe_cost_usd,
        "summary": summary,
        "causal_findings": [f.model_dump() for f in causal_findings],
        "findings": [_finding_json(ad) for s in DISPLAY_ORDER for ad in by_severity[s]],
    }

    human_md = _render_human_md(
        profile_a_source=profile_a_source,
        profile_b_source=profile_b_source,
        by_severity=by_severity,
        causal_findings=causal_findings,
        fail_on=fail_on,
        exit_code=exit_code,
        probe_cost_usd=probe_cost_usd,
    )

    return Report(human_md=human_md, machine_json=machine_json, exit_code=exit_code)


def _render_human_md(
    *,
    profile_a_source: str,
    profile_b_source: str,
    by_severity: dict[Severity, list[AnnotatedDiff]],
    causal_findings: list[CausalFinding],
    fail_on: Severity | None,
    exit_code: int,
    probe_cost_usd: float | None = None,
) -> str:
    lines: list[str] = []
    lines.append("# CatalogDiff Report")
    lines.append("")
    lines.append(f"- **A:** `{profile_a_source}`")
    lines.append(f"- **B:** `{profile_b_source}`")
    lines.append(f"- **Fail-on:** {fail_on.value if fail_on else 'none (report only)'}")
    result = "PASS" if exit_code == EXIT_OK else "FAIL"
    lines.append(f"- **Result:** {result}")
    if probe_cost_usd is not None:
        lines.append(f"- **Probe spend:** ${probe_cost_usd:.4f}")
    lines.append("")

    confirmed = [f for f in causal_findings if f.confirmed]
    unconfirmed = [f for f in causal_findings if not f.confirmed and not f.skipped]
    skipped = [f for f in causal_findings if f.skipped]

    if confirmed:
        lines.append("## Confirmed cause -> effect findings")
        lines.append("")
        for f in confirmed:
            lines.append(f"- **{f.cause_field}** ({f.cause_diff_outcome}) via `{f.probe_name}`")
            lines.append(f"  - expected: {f.expected_effect}")
            lines.append(f"  - observed: {f.observed_effect}")
        lines.append("")

    for severity in DISPLAY_ORDER:
        diffs = by_severity[severity]
        lines.append(f"## {severity.value.upper()} ({len(diffs)})")
        lines.append("")
        if not diffs:
            lines.append("None.")
        else:
            for ad in diffs:
                lines.append(f"- `{ad.path}`: {ad.field_diff.rationale} _(rule: {ad.policy_rule})_")
        lines.append("")

    if unconfirmed or skipped:
        lines.append("## Probes run without a confirmed effect")
        lines.append("")
        for f in unconfirmed:
            lines.append(f"- **{f.cause_field}** via `{f.probe_name}`: {f.observed_effect} (not significant)")
        for f in skipped:
            lines.append(f"- **{f.cause_field}** via `{f.probe_name}`: skipped ({f.skip_reason})")
        lines.append("")

    return "\n".join(lines)
