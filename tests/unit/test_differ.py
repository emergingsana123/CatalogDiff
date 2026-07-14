from __future__ import annotations

from catalogdiff.adapters import yaml_adapter
from catalogdiff.differ import DiffOutcome, diff


def _profile(**overrides):
    base = {
        "model": {"name": "m", "endpoint": "e1"},
        "limits": {"max_output": {"value": 8192, "unit": "tokens", "tokenizer_id": "tok1"}},
        "truncation": {"unit": "tokens"},
        "sampling_defaults": {"temperature": 1.0},
    }
    for path, value in overrides.items():
        cur = base
        parts = path.split(".")
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = value
    return yaml_adapter.load(base)


def test_bytes_vs_tokens_numerically_equal_is_unit_mismatch_not_equal():
    """THE flagship regression: this is the tool's reason for existing.
    Two numerically-equal truncation limits under different units must
    never collapse to EQUAL."""
    a = _profile(**{"limits.max_output": {"value": 8192, "unit": "bytes"}})
    b = _profile(**{"limits.max_output": {"value": 8192, "unit": "tokens"}})
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["limits.max_output"].outcome == DiffOutcome.UNIT_MISMATCH
    assert diffs["limits.max_output"].outcome != DiffOutcome.EQUAL


def test_equal_quantities_same_unit_are_equal():
    a = _profile()
    b = _profile()
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["limits.max_output"].outcome == DiffOutcome.EQUAL


def test_bare_number_vs_known_unit_is_semantic_unverifiable_not_equal():
    a = _profile(**{"limits.max_output": {"value": 8192, "unit": "tokens"}})
    b = _profile(**{"limits.max_output": 8192})
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["limits.max_output"].outcome == DiffOutcome.SEMANTIC_UNVERIFIABLE


def test_tokenizer_mismatch_same_unit_is_semantic_unverifiable():
    a = _profile(**{"limits.max_output": {"value": 8192, "unit": "tokens", "tokenizer_id": "tok1"}})
    b = _profile(**{"limits.max_output": {"value": 8192, "unit": "tokens", "tokenizer_id": "tok2"}})
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["limits.max_output"].outcome == DiffOutcome.SEMANTIC_UNVERIFIABLE


def test_value_diff_same_unit():
    a = _profile(**{"limits.max_output": {"value": 8192, "unit": "tokens"}})
    b = _profile(**{"limits.max_output": {"value": 4096, "unit": "tokens"}})
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["limits.max_output"].outcome == DiffOutcome.VALUE_DIFF


def test_within_tolerance():
    a = _profile(**{"sampling_defaults.temperature": 1.0})
    b = _profile(**{"sampling_defaults.temperature": 1.005})
    diffs = {d.path: d for d in diff(a, b, tolerances={"sampling_defaults.temperature": 0.02})}
    assert diffs["sampling_defaults.temperature"].outcome == DiffOutcome.WITHIN_TOLERANCE


def test_present_in_a_only_and_b_only():
    a = yaml_adapter.load({"model": {"name": "m"}, "extra_a": 1})
    b = yaml_adapter.load({"model": {"name": "m"}, "extra_b": 2})
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["raw_extras.extra_a"].outcome == DiffOutcome.PRESENT_IN_A_ONLY
    assert diffs["raw_extras.extra_b"].outcome == DiffOutcome.PRESENT_IN_B_ONLY


def test_type_diff():
    a = yaml_adapter.load({"model": {"name": "m"}, "quirk": 42})
    b = yaml_adapter.load({"model": {"name": "m"}, "quirk": "42"})
    diffs = {d.path: d for d in diff(a, b)}
    assert diffs["raw_extras.quirk"].outcome == DiffOutcome.TYPE_DIFF


def test_determinism_100_runs_identical():
    a = _profile(**{"limits.max_output": {"value": 8192, "unit": "bytes"}})
    b = _profile(**{"limits.max_output": {"value": 8192, "unit": "tokens"}})
    first = diff(a, b)
    for _ in range(100):
        again = diff(a, b)
        assert again == first
