"""Generic YAML adapter: raw -> canonical.

This adapter defines CatalogDiff's own provider-agnostic YAML format for
catalogs that don't come from a specific vendor API (internal configs,
hand-authored test fixtures, ad-hoc exports). Provider-specific adapters
(Azure, Bedrock, ...) are separate modules that map into the same
CanonicalProfile and can be added later without touching this one.

Contract:
  - Unknown top-level sections and unknown keys within a known section are
    never dropped: they land in raw_extras under a dotted path.
  - A numeric limit given as a bare number (no unit) loads with
    unit=UNKNOWN, confidence=LOW. It is never guessed into a real unit.
  - Malformed input raises ProfileLoadError; it never crashes with a raw
    exception and never returns a half-built profile.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from catalogdiff.schema.errors import ProfileLoadError
from catalogdiff.schema.models import (
    CURRENT_SCHEMA_VERSION,
    BoundaryBehavior,
    CanonicalProfile,
    Capabilities,
    Confidence,
    Limits,
    ModelIdentity,
    Provenance,
    Reasoning,
    ReasoningMode,
    SamplingDefaults,
    ToolCalling,
    ToolChoiceDefault,
    ToolFormat,
    Truncation,
    TypedQuantity,
    Unit,
    check_schema_version,
)

ADAPTER_NAME = "generic_yaml"

_TOP_LEVEL_SECTIONS = {
    "schema_version",
    "model",
    "limits",
    "truncation",
    "tool_calling",
    "reasoning",
    "sampling_defaults",
    "capabilities",
}


def load(path_or_dict: str | Path | dict, *, source_file_hash: str | None = None) -> CanonicalProfile:
    """Load a generic-YAML profile (file path or already-parsed dict) into canonical form."""
    raw, source = _read_raw(path_or_dict)

    if not isinstance(raw, dict):
        raise ProfileLoadError(
            f"expected a mapping at top level, got {type(raw).__name__}", source=source
        )

    declared_version = raw.get("schema_version")
    if declared_version is not None:
        check_schema_version(str(declared_version), source=source)

    extras: dict[str, Any] = {}

    model_raw = raw.get("model")
    if not isinstance(model_raw, dict):
        raise ProfileLoadError(
            "missing or invalid required section 'model'", source=source, field="model"
        )
    model_identity = _parse_model_identity(model_raw, source, extras)

    limits = _parse_limits(raw.get("limits") or {}, source, extras)
    truncation = _parse_truncation(raw.get("truncation") or {}, source, extras)
    tool_calling = _parse_tool_calling(raw.get("tool_calling") or {}, source, extras)
    reasoning = _parse_reasoning(raw.get("reasoning") or {}, source, extras)
    sampling_defaults = _parse_sampling_defaults(raw.get("sampling_defaults") or {}, source, extras)
    capabilities = _parse_capabilities(raw.get("capabilities") or {}, source, extras)

    for key, value in raw.items():
        if key not in _TOP_LEVEL_SECTIONS:
            extras[key] = value

    provenance = Provenance(adapter=ADAPTER_NAME, source_file_hash=source_file_hash)

    return CanonicalProfile(
        schema_version=CURRENT_SCHEMA_VERSION,
        model_identity=model_identity,
        limits=limits,
        truncation=truncation,
        tool_calling=tool_calling,
        reasoning=reasoning,
        sampling_defaults=sampling_defaults,
        capabilities=capabilities,
        provenance=provenance,
        raw_extras=extras,
    )


def _read_raw(path_or_dict: str | Path | dict) -> tuple[Any, str]:
    if isinstance(path_or_dict, dict):
        return path_or_dict, "<dict>"

    if not isinstance(path_or_dict, (str, Path)):
        raise ProfileLoadError(
            f"expected a file path or a mapping, got {type(path_or_dict).__name__}", source=repr(path_or_dict)
        )

    source = str(path_or_dict)
    try:
        with open(path_or_dict, "r") as f:
            text = f.read()
    except FileNotFoundError as e:
        raise ProfileLoadError("file not found", source=source) from e
    except OSError as e:
        raise ProfileLoadError(f"could not read file: {e}", source=source) from e

    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ProfileLoadError(f"invalid YAML: {e}", source=source) from e

    if raw is None:
        raise ProfileLoadError("file is empty", source=source)

    return raw, source


def _pop_extras(d: dict, known_keys: set[str], prefix: str, extras: dict[str, Any]) -> None:
    for key, value in d.items():
        if key not in known_keys:
            extras[f"{prefix}.{key}"] = value


def _parse_model_identity(d: dict, source: str, extras: dict[str, Any]) -> ModelIdentity:
    known = {"name", "version", "endpoint", "provider", "tokenizer_id", "deployment_hash"}
    if "name" not in d:
        raise ProfileLoadError("model.name is required", source=source, field="model.name")
    _pop_extras(d, known, "model", extras)
    return ModelIdentity(
        name=d["name"],
        version=d.get("version"),
        endpoint=d.get("endpoint"),
        provider=d.get("provider"),
        tokenizer_id=d.get("tokenizer_id"),
        deployment_hash=d.get("deployment_hash"),
    )


def _parse_typed_quantity(raw_value: Any, field_path: str, source: str) -> TypedQuantity | None:
    if raw_value is None:
        return None

    if isinstance(raw_value, bool):
        raise ProfileLoadError(
            f"expected number or mapping for typed quantity, got bool", source=source, field=field_path
        )

    if isinstance(raw_value, (int, float)):
        return TypedQuantity(
            value=float(raw_value),
            unit=Unit.UNKNOWN,
            confidence=Confidence.LOW,
            source=field_path,
        )

    if isinstance(raw_value, dict):
        if "value" not in raw_value or raw_value["value"] is None:
            raise ProfileLoadError(
                "typed quantity is missing required key 'value'", source=source, field=field_path
            )
        try:
            value = float(raw_value["value"])
        except (TypeError, ValueError) as e:
            raise ProfileLoadError(
                f"typed quantity 'value' is not numeric: {raw_value['value']!r}",
                source=source,
                field=field_path,
            ) from e

        unit_raw = raw_value.get("unit")
        if unit_raw is None:
            unit = Unit.UNKNOWN
            confidence = Confidence.LOW
        else:
            try:
                unit = Unit(unit_raw)
            except ValueError as e:
                raise ProfileLoadError(
                    f"unknown unit {unit_raw!r} (expected one of {[u.value for u in Unit]})",
                    source=source,
                    field=field_path,
                ) from e
            confidence_raw = raw_value.get("confidence", "high")
            try:
                confidence = Confidence(confidence_raw)
            except ValueError as e:
                raise ProfileLoadError(
                    f"unknown confidence {confidence_raw!r}", source=source, field=field_path
                ) from e

        return TypedQuantity(
            value=value,
            unit=unit,
            tokenizer_id=raw_value.get("tokenizer_id"),
            source=raw_value.get("source", field_path),
            confidence=confidence,
        )

    raise ProfileLoadError(
        f"expected number or mapping for typed quantity, got {type(raw_value).__name__}",
        source=source,
        field=field_path,
    )


def _parse_limits(d: dict, source: str, extras: dict[str, Any]) -> Limits:
    known = {"max_input", "max_output", "context_window"}
    _pop_extras(d, known, "limits", extras)
    return Limits(
        max_input=_parse_typed_quantity(d.get("max_input"), "limits.max_input", source),
        max_output=_parse_typed_quantity(d.get("max_output"), "limits.max_output", source),
        context_window=_parse_typed_quantity(d.get("context_window"), "limits.context_window", source),
    )


def _parse_enum(enum_cls, raw_value: Any, field_path: str, source: str, default):
    if raw_value is None:
        return default
    try:
        return enum_cls(raw_value)
    except ValueError as e:
        allowed = [m.value for m in enum_cls]
        raise ProfileLoadError(
            f"unknown value {raw_value!r} for {field_path} (expected one of {allowed})",
            source=source,
            field=field_path,
        ) from e


def _parse_truncation(d: dict, source: str, extras: dict[str, Any]) -> Truncation:
    known = {"unit", "tokenizer_id", "boundary_behavior"}
    _pop_extras(d, known, "truncation", extras)
    return Truncation(
        unit=_parse_enum(Unit, d.get("unit"), "truncation.unit", source, Unit.UNKNOWN),
        tokenizer_id=d.get("tokenizer_id"),
        boundary_behavior=_parse_enum(
            BoundaryBehavior,
            d.get("boundary_behavior"),
            "truncation.boundary_behavior",
            source,
            BoundaryBehavior.UNKNOWN,
        ),
    )


def _parse_tool_calling(d: dict, source: str, extras: dict[str, Any]) -> ToolCalling:
    known = {"enabled", "max_tools", "parallel_tool_calls", "tool_choice_default", "format"}
    _pop_extras(d, known, "tool_calling", extras)
    return ToolCalling(
        enabled=d.get("enabled"),
        max_tools=d.get("max_tools"),
        parallel_tool_calls=d.get("parallel_tool_calls"),
        tool_choice_default=_parse_enum(
            ToolChoiceDefault,
            d.get("tool_choice_default"),
            "tool_calling.tool_choice_default",
            source,
            ToolChoiceDefault.UNKNOWN,
        ),
        format=_parse_enum(ToolFormat, d.get("format"), "tool_calling.format", source, ToolFormat.UNKNOWN),
    )


def _parse_reasoning(d: dict, source: str, extras: dict[str, Any]) -> Reasoning:
    known = {"supported", "mode", "budget", "exposed"}
    _pop_extras(d, known, "reasoning", extras)
    return Reasoning(
        supported=d.get("supported"),
        mode=_parse_enum(ReasoningMode, d.get("mode"), "reasoning.mode", source, ReasoningMode.UNKNOWN),
        budget=_parse_typed_quantity(d.get("budget"), "reasoning.budget", source),
        exposed=d.get("exposed"),
    )


def _parse_sampling_defaults(d: dict, source: str, extras: dict[str, Any]) -> SamplingDefaults:
    known = {"temperature", "top_p", "top_k", "frequency_penalty", "presence_penalty"}
    _pop_extras(d, known, "sampling_defaults", extras)
    return SamplingDefaults(
        temperature=d.get("temperature"),
        top_p=d.get("top_p"),
        top_k=d.get("top_k"),
        frequency_penalty=d.get("frequency_penalty"),
        presence_penalty=d.get("presence_penalty"),
    )


def _parse_capabilities(d: dict, source: str, extras: dict[str, Any]) -> Capabilities:
    known = {"streaming", "json_mode", "vision", "function_calling"}
    _pop_extras(d, known, "capabilities", extras)
    return Capabilities(
        streaming=d.get("streaming"),
        json_mode=d.get("json_mode"),
        vision=d.get("vision"),
        function_calling=d.get("function_calling"),
    )
