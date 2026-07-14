from __future__ import annotations

from catalogdiff.adapters import yaml_adapter
from catalogdiff.differ import diff
from catalogdiff.policy import Severity
from catalogdiff.policy import apply as apply_policy
from catalogdiff.policy import load_default
from catalogdiff.policy.models import AllowlistEntry


def test_unit_mismatch_on_truncation_maps_to_critical():
    a = yaml_adapter.load({"model": {"name": "m"}, "truncation": {"unit": "bytes"}})
    b = yaml_adapter.load({"model": {"name": "m"}, "truncation": {"unit": "tokens"}})
    diffs = diff(a, b)
    annotated = apply_policy(diffs, load_default())
    match = next(ad for ad in annotated if ad.path == "truncation.unit")
    assert match.severity == Severity.CRITICAL


def test_deployment_hash_diff_maps_to_cosmetic_not_critical():
    a = yaml_adapter.load({"model": {"name": "m", "deployment_hash": "h1"}})
    b = yaml_adapter.load({"model": {"name": "m", "deployment_hash": "h2"}})
    diffs = diff(a, b)
    annotated = apply_policy(diffs, load_default())
    match = next(ad for ad in annotated if ad.path == "model_identity.deployment_hash")
    assert match.severity == Severity.COSMETIC


def test_no_false_positive_critical_on_legitimately_equivalent_pairs():
    """False-positive tracking: pairs that are genuinely equivalent (only
    deployment hash and version differ, both policy-downgraded) must never
    produce a CRITICAL finding."""
    a = yaml_adapter.load({"model": {"name": "m", "deployment_hash": "h1", "version": "v1"}})
    b = yaml_adapter.load({"model": {"name": "m", "deployment_hash": "h2", "version": "v2"}})
    diffs = diff(a, b)
    annotated = apply_policy(diffs, load_default())
    assert all(ad.severity != Severity.CRITICAL for ad in annotated)


def test_allowlist_downgrades_and_records_reason():
    a = yaml_adapter.load({"model": {"name": "m", "endpoint": "e1"}})
    b = yaml_adapter.load({"model": {"name": "m", "endpoint": "e2"}})
    diffs = diff(a, b)

    policy = load_default()
    policy.allowlist.append(AllowlistEntry(path="model_identity.endpoint", reason="expected to differ across regions"))

    annotated = apply_policy(diffs, policy)
    match = next(ad for ad in annotated if ad.path == "model_identity.endpoint")
    assert match.severity == Severity.COSMETIC
    assert "allowlist" in match.policy_rule
    assert "expected to differ across regions" in match.policy_rule


def test_equal_outcome_never_gets_a_severity():
    # truncation.unit is set explicitly (not left to default to unknown on
    # both sides) so every field is a genuine EQUAL, not a both-sides-unknown
    # SEMANTIC_UNVERIFIABLE (which correctly does get a severity: see
    # test_both_sides_unknown_truncation_unit_is_unverifiable_not_equal).
    a = yaml_adapter.load({"model": {"name": "m"}, "truncation": {"unit": "tokens"}})
    b = yaml_adapter.load({"model": {"name": "m"}, "truncation": {"unit": "tokens"}})
    diffs = diff(a, b)
    annotated = apply_policy(diffs, load_default())
    assert all(ad.severity is None for ad in annotated)


def test_both_sides_unknown_truncation_unit_is_unverifiable_not_equal():
    """Two profiles that both simply omit unit metadata are not confirmed
    equivalent — that's still SEMANTIC_UNVERIFIABLE, per the governing rule
    that 'unknown' never collapses to 'equal', even when both sides agree
    on not knowing."""
    a = yaml_adapter.load({"model": {"name": "m"}})
    b = yaml_adapter.load({"model": {"name": "m"}})
    diffs = diff(a, b)
    annotated = apply_policy(diffs, load_default())
    match = next(ad for ad in annotated if ad.path == "truncation.unit")
    assert match.severity == Severity.UNVERIFIABLE
