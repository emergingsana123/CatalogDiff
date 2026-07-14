from __future__ import annotations

import pytest

from catalogdiff.adapters import yaml_adapter
from catalogdiff.schema.errors import SchemaVersionError
from catalogdiff.schema.models import Confidence, Unit, check_schema_version


def test_golden_full_profile_loads_expected_canonical_values(fixtures_dir):
    profile = yaml_adapter.load(fixtures_dir / "generic_yaml" / "full_profile.yaml")

    assert profile.model_identity.name == "gpt-5.5"
    assert profile.model_identity.provider == "azure"
    assert profile.limits.max_output.value == 8192
    assert profile.limits.max_output.unit == Unit.TOKENS
    assert profile.limits.max_output.confidence == Confidence.HIGH
    assert profile.truncation.boundary_behavior.value == "hard_cut"
    assert profile.tool_calling.max_tools == 128
    assert profile.reasoning.budget.value == 32000
    assert profile.sampling_defaults.temperature == 1.0
    assert profile.capabilities.vision is False
    assert profile.raw_extras["custom_provider_quirk"] == "some value the schema doesn't model yet"


def test_bare_numeric_limit_loads_as_unknown_unit_low_confidence():
    """Negative test: a numeric limit with no unit metadata must never default
    to a real unit — it is unit=unknown, confidence=low, never guessed."""
    profile = yaml_adapter.load({"model": {"name": "m"}, "limits": {"max_output": 8192}})

    assert profile.limits.max_output.value == 8192
    assert profile.limits.max_output.unit == Unit.UNKNOWN
    assert profile.limits.max_output.confidence == Confidence.LOW


def test_units_survive_to_canonical_object_unnormalized():
    """Never-normalize test: units present in the source must survive to the
    canonical object exactly, never coerced to a different unit."""
    profile = yaml_adapter.load(
        {
            "model": {"name": "m"},
            "limits": {"max_output": {"value": 8192, "unit": "bytes", "tokenizer_id": "x"}},
        }
    )
    assert profile.limits.max_output.unit == Unit.BYTES
    assert profile.limits.max_output.tokenizer_id == "x"


def test_schema_version_mismatch_fails_loudly():
    """An old/foreign schema version must never be silently accepted."""
    with pytest.raises(SchemaVersionError):
        check_schema_version("99.0.0", source="test")


def test_schema_version_mismatch_in_adapter_fails_loudly():
    with pytest.raises(Exception):
        yaml_adapter.load({"schema_version": "0.0.1", "model": {"name": "m"}})
