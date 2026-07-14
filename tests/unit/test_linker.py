from __future__ import annotations

from catalogdiff.adapters import yaml_adapter
from catalogdiff.differ import diff
from catalogdiff.linker import REGISTRY, run_linker, select_probes
from catalogdiff.probes.backend import FakeBackend
from catalogdiff.probes.cache import ProbeCache
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.cost_guard import CostGuard
from catalogdiff.probes.task_suite import select_tasks


def _pair(unit_a: str, unit_b: str):
    a = yaml_adapter.load(
        {"model": {"name": "m"}, "limits": {"max_output": {"value": 8192, "unit": unit_a}}, "truncation": {"unit": unit_a}}
    )
    b = yaml_adapter.load(
        {"model": {"name": "m"}, "limits": {"max_output": {"value": 8192, "unit": unit_b}}, "truncation": {"unit": unit_b}}
    )
    return a, b


def _full_pair():
    """A pair that diverges on all three probe-backed dimensions at once:
    truncation unit, tool-calling, and reasoning."""
    a = yaml_adapter.load(
        {
            "model": {"name": "m"},
            "limits": {"max_output": {"value": 8192, "unit": "bytes"}},
            "truncation": {"unit": "bytes"},
            "tool_calling": {"enabled": True, "tool_choice_default": "auto"},
            "reasoning": {"supported": True},
        }
    )
    b = yaml_adapter.load(
        {
            "model": {"name": "m"},
            "limits": {"max_output": {"value": 8192, "unit": "tokens"}},
            "truncation": {"unit": "tokens"},
            "tool_calling": {"enabled": False},
            "reasoning": {"supported": False},
        }
    )
    return a, b


def test_end_to_end_cause_effect_slice_confirms_flagship_bug(tmp_path):
    """Flagship acceptance test: static flags bytes-vs-tokens -> linker
    selects the truncation-boundary probe -> probe confirms a measured
    effect -> the report can link cause to effect. This is the headline
    claim made real."""
    a, b = _pair("bytes", "tokens")
    diffs = diff(a, b)

    config = ProbeConfig(min_n=8, seed=0)
    tasks = select_tasks(seed=0, n=8, budget_a_tokens=2048, budget_b_tokens=8192)
    # A candidate budget (2048 tokens) truncates a 3000-token request; B's
    # candidate budget (8192 tokens) does not.
    requested = {t: 3000 for t in tasks}
    backend = FakeBackend(requested_tokens_per_task=requested)
    cache = ProbeCache(path=tmp_path / "cache.json")
    guard = CostGuard(max_calls=100, max_cost_usd=None)

    findings = run_linker(diffs, a, b, backend, config, cache, guard)
    assert len(findings) == 1
    finding = findings[0]
    assert finding.confirmed is True
    assert finding.cause_field in ("limits.max_output", "truncation.unit")


def test_negative_clears_suspicion_when_no_behavioral_effect(tmp_path):
    """Negative test: a flagged field with no real behavioral difference
    must yield confirmed=False, not a false confirmation."""
    a, b = _pair("bytes", "tokens")
    diffs = diff(a, b)

    config = ProbeConfig(min_n=8, seed=0)
    tasks = select_tasks(seed=0, n=8, budget_a_tokens=2048, budget_b_tokens=8192)
    # Requested length is short enough that neither candidate budget truncates.
    requested = {t: 10 for t in tasks}
    backend = FakeBackend(requested_tokens_per_task=requested)
    cache = ProbeCache(path=tmp_path / "cache.json")
    guard = CostGuard(max_calls=100, max_cost_usd=None)

    findings = run_linker(diffs, a, b, backend, config, cache, guard)
    assert findings[0].confirmed is False
    assert findings[0].skipped is False


def test_skipped_when_unit_unknown_on_one_side(tmp_path):
    a = yaml_adapter.load({"model": {"name": "m"}, "limits": {"max_output": {"value": 8192, "unit": "tokens"}}, "truncation": {"unit": "tokens"}})
    b = yaml_adapter.load({"model": {"name": "m"}, "limits": {"max_output": 8192}, "truncation": {"unit": "unknown"}})
    diffs = diff(a, b)

    config = ProbeConfig(min_n=8, seed=0)
    backend = FakeBackend()
    cache = ProbeCache(path=tmp_path / "cache.json")
    guard = CostGuard(max_calls=100, max_cost_usd=None)

    findings = run_linker(diffs, a, b, backend, config, cache, guard)
    assert findings[0].skipped is True
    assert findings[0].confirmed is False


def test_registry_coverage_every_entry_has_a_matching_case():
    """Coverage test: every registry entry must have at least one diff shape
    (exercised elsewhere in the suite) that selects it."""
    a, b = _full_pair()
    diffs = diff(a, b)
    selections = select_probes(diffs)
    matched_names = {entry.name for _, entry in selections}
    assert {entry.name for entry in REGISTRY} == matched_names


def test_select_probes_dedups_to_one_probe_per_registry_entry():
    a, b = _full_pair()
    diffs = diff(a, b)
    selections = select_probes(diffs)
    names = [entry.name for _, entry in selections]
    assert len(names) == len(set(names))


def test_tool_call_rate_probe_confirms_via_linker(tmp_path):
    a, b = _full_pair()
    diffs = diff(a, b)

    from catalogdiff.probes.tool_call_task_suite import select_tool_call_tasks

    config = ProbeConfig(min_n=8, seed=0)
    tasks = select_tool_call_tasks(seed=0, n=8)
    backend = FakeBackend(tool_calls_per_task={t: 2 for t in tasks})
    cache = ProbeCache(path=tmp_path / "cache.json")
    guard = CostGuard(max_calls=1000, max_cost_usd=None)

    findings = run_linker(diffs, a, b, backend, config, cache, guard)
    tool_finding = next(f for f in findings if f.probe_name == "tool_call_rate")
    assert tool_finding.confirmed is True
    assert tool_finding.cause_field == "tool_calling.enabled"


def test_reasoning_invocation_probe_confirms_via_linker(tmp_path):
    a, b = _full_pair()
    diffs = diff(a, b)

    from catalogdiff.probes.reasoning_task_suite import select_reasoning_tasks

    config = ProbeConfig(min_n=8, seed=0)
    tasks = select_reasoning_tasks(seed=0, n=8)
    backend = FakeBackend(reasoning_invoked_per_task={t: True for t in tasks})
    cache = ProbeCache(path=tmp_path / "cache.json")
    guard = CostGuard(max_calls=1000, max_cost_usd=None)

    findings = run_linker(diffs, a, b, backend, config, cache, guard)
    reasoning_finding = next(f for f in findings if f.probe_name == "reasoning_invocation")
    assert reasoning_finding.confirmed is True
    assert reasoning_finding.cause_field == "reasoning.supported"
