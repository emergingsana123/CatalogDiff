"""Runs the synthetic + real regression suite and reports recall / false-positive rate.

This is the tool measuring its own accuracy: every schema or severity
change reruns this and the numbers move, instead of "caught 12 of 15"
being an anecdote nobody reruns.
"""

from __future__ import annotations

from collections import defaultdict

from catalogdiff.adapters import yaml_adapter
from catalogdiff.benchmark.models import BenchmarkCase, BenchmarkResult, CaseResult, Miss
from catalogdiff.benchmark.real_cases import REAL_CASES
from catalogdiff.benchmark.synthetic_cases import SYNTHETIC_CASES
from catalogdiff.differ import diff as run_diff
from catalogdiff.policy import Policy, Severity
from catalogdiff.policy import apply as apply_policy
from catalogdiff.policy import load_default


def _evaluate_case(case: BenchmarkCase, policy: Policy) -> CaseResult:
    profile_a = yaml_adapter.load(case.profile_a)
    profile_b = yaml_adapter.load(case.profile_b)
    diffs = run_diff(profile_a, profile_b, tolerances=policy.tolerances)
    annotated = apply_policy(diffs, policy)
    match = next((ad for ad in annotated if ad.path == case.expect_path), None)

    if case.is_false_positive_guard:
        fired_critical = match is not None and match.severity == Severity.CRITICAL
        matched_expected = match is not None and match.severity == case.expect_severity
        passed = (not fired_critical) and matched_expected
        detail = (
            f"severity={match.severity.value if match and match.severity else None} "
            f"(expected {case.expect_severity.value if case.expect_severity else None}, "
            f"must not be critical)"
        )
    else:
        passed = (
            match is not None
            and match.outcome == case.expect_outcome
            and match.severity == case.expect_severity
        )
        if match is None:
            detail = f"no finding at {case.expect_path}"
        else:
            detail = (
                f"outcome={match.outcome.value} severity={match.severity.value if match.severity else None} "
                f"(expected outcome={case.expect_outcome.value if case.expect_outcome else None}, "
                f"severity={case.expect_severity.value if case.expect_severity else None})"
            )

    return CaseResult(case_id=case.id, category=case.category, passed=passed, detail=detail, is_false_positive_guard=case.is_false_positive_guard)


def run_benchmark(policy: Policy | None = None, cases: list[BenchmarkCase] | None = None) -> BenchmarkResult:
    policy = policy or load_default()
    all_cases = cases if cases is not None else [*SYNTHETIC_CASES, *REAL_CASES]

    results = [_evaluate_case(c, policy) for c in all_cases]
    case_by_id = {c.id: c for c in all_cases}

    detection_results = [r for r in results if not r.is_false_positive_guard]
    fp_guard_results = [r for r in results if r.is_false_positive_guard]

    category_totals: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        category_totals[r.category].append(r.passed)
    recall_per_category = {cat: sum(v) / len(v) for cat, v in category_totals.items()}

    overall_recall = (sum(r.passed for r in detection_results) / len(detection_results)) if detection_results else 1.0
    false_positive_rate = (
        sum(not r.passed for r in fp_guard_results) / len(fp_guard_results) if fp_guard_results else 0.0
    )

    misses = [
        Miss(
            case_id=r.case_id,
            category=r.category,
            reason=r.detail,
            root_cause_bucket=case_by_id[r.case_id].likely_root_cause,
        )
        for r in results
        if not r.passed
    ]

    return BenchmarkResult(
        case_results=results,
        recall_per_category=recall_per_category,
        overall_recall=overall_recall,
        false_positive_rate=false_positive_rate,
        misses=misses,
    )
