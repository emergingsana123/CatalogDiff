from __future__ import annotations

from catalogdiff.benchmark import run_benchmark
from catalogdiff.benchmark.real_cases import REAL_CASES
from catalogdiff.benchmark.synthetic_cases import SYNTHETIC_CASES
from catalogdiff.differ.types import DiffOutcome, FieldDiff


def test_benchmark_passes_cleanly_on_the_real_detector():
    result = run_benchmark()
    assert result.overall_recall == 1.0
    assert result.false_positive_rate == 0.0
    assert result.misses == []


def test_benchmark_detects_a_deliberately_broken_detector(monkeypatch):
    """The benchmark must be able to fail: a detector that reports
    everything as EQUAL should show degraded recall, not a false pass."""

    def broken_diff(a, b, tolerances=None):
        return [FieldDiff(path="nonexistent.path", outcome=DiffOutcome.EQUAL, rationale="broken detector always says equal")]

    monkeypatch.setattr("catalogdiff.benchmark.core.run_diff", broken_diff)
    result = run_benchmark()
    assert result.overall_recall < 1.0
    assert len(result.misses) > 0


def test_at_least_two_real_pairs_in_the_eval_set():
    assert len(REAL_CASES) >= 2


def test_at_least_fifteen_synthetic_cases():
    assert len(SYNTHETIC_CASES) >= 15


def test_every_miss_is_categorized_by_root_cause(monkeypatch):
    def broken_diff(a, b, tolerances=None):
        return [FieldDiff(path="nonexistent.path", outcome=DiffOutcome.EQUAL, rationale="broken")]

    monkeypatch.setattr("catalogdiff.benchmark.core.run_diff", broken_diff)
    result = run_benchmark()
    valid_buckets = {"schema_gap", "severity_mislabel", "semantic_blind_spot"}
    assert all(m.root_cause_bucket in valid_buckets for m in result.misses)
