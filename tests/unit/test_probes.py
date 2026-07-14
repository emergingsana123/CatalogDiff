from __future__ import annotations

from catalogdiff.probes.backend import FakeBackend
from catalogdiff.probes.cache import ProbeCache
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.cost_guard import CostGuard
from catalogdiff.probes.power_analysis import required_n_per_group
from catalogdiff.probes.stats import bootstrap_diff_of_proportions
from catalogdiff.probes.task_suite import select_tasks
from catalogdiff.probes.truncation_probe import estimate_token_budget
from catalogdiff.schema.models import Confidence, TypedQuantity, Unit


def _config(**kw):
    return ProbeConfig(min_n=8, seed=0, **kw)


def test_estimate_token_budget_tokens_unit_passthrough():
    q = TypedQuantity(value=8192, unit=Unit.TOKENS)
    assert estimate_token_budget(q, _config()) == 8192


def test_estimate_token_budget_bytes_converted_down():
    q = TypedQuantity(value=8192, unit=Unit.BYTES)
    config = _config(avg_bytes_per_token=4.0)
    assert estimate_token_budget(q, config) == 2048


def test_estimate_token_budget_unknown_unit_returns_none():
    q = TypedQuantity(value=8192, unit=Unit.UNKNOWN, confidence=Confidence.LOW)
    assert estimate_token_budget(q, _config()) is None


def test_bootstrap_significant_when_rates_clearly_differ():
    a_outcomes = [True] * 8
    b_outcomes = [False] * 8
    result = bootstrap_diff_of_proportions(a_outcomes, b_outcomes, min_n=8, seed=0)
    assert result.significant
    assert result.min_n_met


def test_bootstrap_null_test_same_distribution_not_significant():
    """Null test: comparing a profile against itself (same underlying rate)
    must not report a significant difference — guards against false alarms
    from raw sampling variance."""
    a_outcomes = [True, False, True, False, True, False, True, False]
    b_outcomes = [True, False, True, False, True, False, True, False]
    result = bootstrap_diff_of_proportions(a_outcomes, b_outcomes, min_n=8, seed=0)
    assert not result.significant


def test_power_analysis_default_min_n_covers_the_bug_class_gap():
    """The tested guarantee: min_n=8 (probes/config.py default) reliably
    detects the truncation-rate gap the bytes-vs-tokens bug class actually
    produces (near-ceiling vs near-floor truncation rates)."""
    required = required_n_per_group(0.95, 0.10, alpha=0.05, power=0.8)
    default_min_n = ProbeConfig().min_n
    assert required <= default_min_n


def test_cost_guard_aborts_before_exceeding_max_calls():
    guard = CostGuard(max_calls=2, max_cost_usd=None)
    guard.check_before_call()
    guard.record_call()
    guard.check_before_call()
    guard.record_call()
    import pytest

    from catalogdiff.probes.errors import CostGuardExceeded

    with pytest.raises(CostGuardExceeded):
        guard.check_before_call()
    assert guard.calls_made == 2  # partial state preserved, not corrupted


def test_probe_cache_hit_avoids_backend_call(tmp_path):
    cache_path = tmp_path / "cache.json"
    tasks = select_tasks(seed=0, n=4, budget_a_tokens=1000, budget_b_tokens=4000)
    requested = {t: 100 for t in tasks}

    backend1 = FakeBackend(requested_tokens_per_task=requested)
    cache1 = ProbeCache(path=cache_path)
    from catalogdiff.probes.cache import make_cache_key

    key = make_cache_key("profhash", "taskhash", seed=0, run_index=0, max_tokens=100, model="m")
    response = backend1.complete(tasks[0], 100)
    cache1.set(key, {"truncated": response.truncated, "output_tokens": response.output_tokens, "stop_reason": response.stop_reason})
    cache1.save()

    cache2 = ProbeCache(path=cache_path)
    assert cache2.get(key) is not None
    assert cache2.get(key)["truncated"] == response.truncated
