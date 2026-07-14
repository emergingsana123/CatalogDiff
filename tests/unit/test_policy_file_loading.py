from __future__ import annotations

from catalogdiff.policy import Severity, load


def test_load_custom_policy_file_merges_over_defaults(tmp_path):
    custom = tmp_path / "custom_policy.yaml"
    custom.write_text(
        """
tolerances:
  sampling_defaults.temperature: 0.5
field_overrides:
  - path: model_identity.endpoint
    severity: cosmetic
    reason: "test override"
"""
    )
    policy = load(custom)
    # merged key-by-key from defaults
    assert policy.tolerances["sampling_defaults.temperature"] == 0.5
    assert policy.tolerances["sampling_defaults.top_p"] == 0.02  # still present from defaults
    # field_overrides replaced wholesale by the user file
    assert len(policy.field_overrides) == 1
    assert policy.field_overrides[0].severity == Severity.COSMETIC


def test_load_with_no_path_returns_defaults():
    policy = load(None)
    assert policy.version == "0.1.0"
    assert any(fo.path == "truncation.unit" for fo in policy.field_overrides)
