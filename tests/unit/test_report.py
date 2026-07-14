from __future__ import annotations

import jsonschema

from catalogdiff.differ.types import DiffOutcome, FieldDiff
from catalogdiff.policy.models import AnnotatedDiff, Severity
from catalogdiff.report import EXIT_GATE_FAILED, EXIT_OK, build_report

REPORT_JSON_SCHEMA = {
    "type": "object",
    "required": [
        "report_schema_version",
        "catalogdiff_version",
        "generated_at",
        "profile_a_source",
        "profile_b_source",
        "exit_code",
        "summary",
        "causal_findings",
        "findings",
    ],
    "properties": {
        "report_schema_version": {"type": "string"},
        "exit_code": {"type": "integer"},
        "summary": {"type": "object"},
        "causal_findings": {"type": "array"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["path", "outcome", "severity", "policy_rule", "rationale"],
            },
        },
    },
}


def _one_diff(path, outcome, severity, rationale="test rationale", rule="test_rule"):
    fd = FieldDiff(path=path, outcome=outcome, a_value="a", b_value="b", rationale=rationale)
    return AnnotatedDiff(field_diff=fd, severity=severity, policy_rule=rule)


def test_golden_report_exact_markdown():
    annotated = [
        _one_diff("limits.max_output", DiffOutcome.UNIT_MISMATCH, Severity.CRITICAL, rationale="unit differs: A=bytes vs B=tokens", rule="outcome_default:unit_mismatch"),
    ]
    report = build_report(
        profile_a_source="a.yaml", profile_b_source="b.yaml", annotated_diffs=annotated, fail_on=Severity.CRITICAL
    )
    expected = (
        "# CatalogDiff Report\n\n"
        "- **A:** `a.yaml`\n"
        "- **B:** `b.yaml`\n"
        "- **Fail-on:** critical\n"
        "- **Result:** FAIL\n\n"
        "## CRITICAL (1)\n\n"
        "- `limits.max_output`: unit differs: A=bytes vs B=tokens _(rule: outcome_default:unit_mismatch)_\n\n"
        "## WARNING (0)\n\n"
        "None.\n\n"
        "## UNVERIFIABLE (0)\n\n"
        "None.\n\n"
        "## COSMETIC (0)\n\n"
        "None.\n"
    )
    assert report.human_md == expected


def test_exit_code_nonzero_iff_critical_present():
    critical = [_one_diff("x", DiffOutcome.UNIT_MISMATCH, Severity.CRITICAL)]
    clean = [_one_diff("x", DiffOutcome.WITHIN_TOLERANCE, Severity.COSMETIC)]

    r1 = build_report(profile_a_source="a", profile_b_source="b", annotated_diffs=critical, fail_on=Severity.CRITICAL)
    r2 = build_report(profile_a_source="a", profile_b_source="b", annotated_diffs=clean, fail_on=Severity.CRITICAL)

    assert r1.exit_code == EXIT_GATE_FAILED
    assert r2.exit_code == EXIT_OK


def test_fail_on_warning_also_fails_on_critical():
    critical = [_one_diff("x", DiffOutcome.UNIT_MISMATCH, Severity.CRITICAL)]
    r = build_report(profile_a_source="a", profile_b_source="b", annotated_diffs=critical, fail_on=Severity.WARNING)
    assert r.exit_code == EXIT_GATE_FAILED


def test_fail_on_critical_does_not_fail_on_warning():
    warning = [_one_diff("x", DiffOutcome.VALUE_DIFF, Severity.WARNING)]
    r = build_report(profile_a_source="a", profile_b_source="b", annotated_diffs=warning, fail_on=Severity.CRITICAL)
    assert r.exit_code == EXIT_OK


def test_json_output_validates_against_schema():
    diffs = [
        _one_diff("limits.max_output", DiffOutcome.UNIT_MISMATCH, Severity.CRITICAL),
        _one_diff("model_identity.version", DiffOutcome.VALUE_DIFF, Severity.COSMETIC),
    ]
    report = build_report(profile_a_source="a", profile_b_source="b", annotated_diffs=diffs, fail_on=Severity.CRITICAL)
    jsonschema.validate(report.machine_json, REPORT_JSON_SCHEMA)


def test_report_orders_critical_before_warning_before_unverifiable_before_cosmetic():
    diffs = [
        _one_diff("c", DiffOutcome.WITHIN_TOLERANCE, Severity.COSMETIC),
        _one_diff("u", DiffOutcome.SEMANTIC_UNVERIFIABLE, Severity.UNVERIFIABLE),
        _one_diff("w", DiffOutcome.VALUE_DIFF, Severity.WARNING),
        _one_diff("x", DiffOutcome.UNIT_MISMATCH, Severity.CRITICAL),
    ]
    report = build_report(profile_a_source="a", profile_b_source="b", annotated_diffs=diffs, fail_on=Severity.CRITICAL)
    severities_in_order = [f["severity"] for f in report.machine_json["findings"]]
    assert severities_in_order == ["critical", "warning", "unverifiable", "cosmetic"]
