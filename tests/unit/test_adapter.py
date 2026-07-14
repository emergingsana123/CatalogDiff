from __future__ import annotations

import pytest

from catalogdiff.adapters import yaml_adapter
from catalogdiff.schema.errors import ProfileLoadError


def test_golden_file_loads_without_error(fixtures_dir):
    profile = yaml_adapter.load(fixtures_dir / "generic_yaml" / "full_profile.yaml")
    assert profile.model_identity.name == "gpt-5.5"


def test_missing_file_raises_structured_error():
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load("/nonexistent/path/does_not_exist.yaml")


def test_malformed_yaml_raises_structured_error(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("model: [unterminated\n  - a\n -b")
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load(bad)


def test_non_mapping_top_level_raises_structured_error():
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load(["just", "a", "list"])


def test_missing_required_model_section_raises_structured_error():
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load({"limits": {}})


def test_missing_model_name_raises_structured_error():
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load({"model": {"provider": "azure"}})


def test_empty_file_raises_structured_error(tmp_path):
    empty = tmp_path / "empty.yaml"
    empty.write_text("")
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load(empty)


def test_unknown_unit_value_raises_structured_error():
    with pytest.raises(ProfileLoadError):
        yaml_adapter.load({"model": {"name": "m"}, "limits": {"max_output": {"value": 100, "unit": "parsecs"}}})


def test_unknown_top_level_keys_preserved_in_raw_extras_not_dropped():
    profile = yaml_adapter.load({"model": {"name": "m"}, "some_future_field": {"nested": 1}})
    assert profile.raw_extras["some_future_field"] == {"nested": 1}


def test_unknown_nested_keys_preserved_in_raw_extras():
    profile = yaml_adapter.load({"model": {"name": "m"}, "tool_calling": {"enabled": True, "some_new_flag": True}})
    assert profile.raw_extras["tool_calling.some_new_flag"] is True
    assert profile.tool_calling.enabled is True
