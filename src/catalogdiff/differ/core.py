"""The static differ: compares two CanonicalProfiles field by field.

Deterministic by construction (no model calls, no randomness): the same
pair of profiles must always produce the identical list of FieldDiffs, in
the same order, so a CI gate built on top of this is trustworthy.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from catalogdiff.differ.types import DiffOutcome, FieldDiff
from catalogdiff.schema.models import CanonicalProfile, TypedQuantity, Unit

DEFAULT_TOLERANCES: dict[str, float] = {}


def _unwrap(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


def _quantity_dump(q: TypedQuantity | None) -> dict | None:
    return q.model_dump(mode="json") if q is not None else None


def diff(a: CanonicalProfile, b: CanonicalProfile, tolerances: dict[str, float] | None = None) -> list[FieldDiff]:
    """Diff two canonical profiles. Returns FieldDiffs in a fixed, deterministic order."""
    tolerances = {**DEFAULT_TOLERANCES, **(tolerances or {})}
    diffs: list[FieldDiff] = []

    diffs.extend(_diff_model_identity(a, b))
    diffs.extend(_diff_limits(a, b, tolerances))
    diffs.extend(_diff_truncation(a, b))
    diffs.extend(_diff_tool_calling(a, b))
    diffs.extend(_diff_reasoning(a, b, tolerances))
    diffs.extend(_diff_sampling_defaults(a, b, tolerances))
    diffs.extend(_diff_capabilities(a, b))
    diffs.extend(_diff_raw_extras(a, b))

    return diffs


def _scalar_diff(path: str, a_val: Any, b_val: Any, *, tolerance: float | None = None) -> FieldDiff:
    a_val = _unwrap(a_val)
    b_val = _unwrap(b_val)

    if a_val is None and b_val is None:
        return FieldDiff(path=path, outcome=DiffOutcome.EQUAL, a_value=None, b_value=None, rationale="both absent")
    if a_val is None:
        return FieldDiff(
            path=path, outcome=DiffOutcome.PRESENT_IN_B_ONLY, a_value=None, b_value=b_val,
            rationale=f"field present only in B (value={b_val!r})",
        )
    if b_val is None:
        return FieldDiff(
            path=path, outcome=DiffOutcome.PRESENT_IN_A_ONLY, a_value=a_val, b_value=None,
            rationale=f"field present only in A (value={a_val!r})",
        )

    a_is_num = isinstance(a_val, (int, float)) and not isinstance(a_val, bool)
    b_is_num = isinstance(b_val, (int, float)) and not isinstance(b_val, bool)

    if type(a_val) is not type(b_val) and not (a_is_num and b_is_num):
        return FieldDiff(
            path=path, outcome=DiffOutcome.TYPE_DIFF, a_value=a_val, b_value=b_val,
            rationale=f"type mismatch: {type(a_val).__name__} vs {type(b_val).__name__}",
        )

    if a_is_num and b_is_num:
        if a_val == b_val:
            return FieldDiff(path=path, outcome=DiffOutcome.EQUAL, a_value=a_val, b_value=b_val, rationale="numerically equal")
        if tolerance:
            denom = max(abs(a_val), abs(b_val), 1e-9)
            if abs(a_val - b_val) / denom <= tolerance:
                return FieldDiff(
                    path=path, outcome=DiffOutcome.WITHIN_TOLERANCE, a_value=a_val, b_value=b_val,
                    rationale=f"differs by {abs(a_val - b_val):g}, within tolerance {tolerance:g}",
                )
        return FieldDiff(
            path=path, outcome=DiffOutcome.VALUE_DIFF, a_value=a_val, b_value=b_val,
            rationale=f"{a_val!r} != {b_val!r}",
        )

    if a_val == b_val:
        return FieldDiff(path=path, outcome=DiffOutcome.EQUAL, a_value=a_val, b_value=b_val, rationale="equal")
    return FieldDiff(path=path, outcome=DiffOutcome.VALUE_DIFF, a_value=a_val, b_value=b_val, rationale=f"{a_val!r} != {b_val!r}")


def _quantity_diff(path: str, a_q: TypedQuantity | None, b_q: TypedQuantity | None, *, tolerance: float | None = None) -> FieldDiff:
    """Compare two typed quantities per the governing rule: unknown-unit or
    mismatched-tokenizer situations are SEMANTIC_UNVERIFIABLE, never EQUAL,
    even when the raw numbers match."""
    if a_q is None and b_q is None:
        return FieldDiff(path=path, outcome=DiffOutcome.EQUAL, a_value=None, b_value=None, rationale="both absent")
    if a_q is None:
        return FieldDiff(
            path=path, outcome=DiffOutcome.PRESENT_IN_B_ONLY, a_value=None, b_value=_quantity_dump(b_q),
            rationale=f"field present only in B (value={b_q.value!r} {b_q.unit.value})",
        )
    if b_q is None:
        return FieldDiff(
            path=path, outcome=DiffOutcome.PRESENT_IN_A_ONLY, a_value=_quantity_dump(a_q), b_value=None,
            rationale=f"field present only in A (value={a_q.value!r} {a_q.unit.value})",
        )

    a_dump, b_dump = _quantity_dump(a_q), _quantity_dump(b_q)

    if a_q.unit == Unit.UNKNOWN or b_q.unit == Unit.UNKNOWN:
        return FieldDiff(
            path=path, outcome=DiffOutcome.SEMANTIC_UNVERIFIABLE, a_value=a_dump, b_value=b_dump,
            rationale=(
                f"unit unknown on at least one side (A={a_q.unit.value}, B={b_q.unit.value}); "
                "numeric equality cannot be trusted as semantic equality"
            ),
        )

    if a_q.unit != b_q.unit:
        return FieldDiff(
            path=path, outcome=DiffOutcome.UNIT_MISMATCH, a_value=a_dump, b_value=b_dump,
            rationale=f"unit differs: A={a_q.unit.value} vs B={b_q.unit.value} (values {a_q.value!r} vs {b_q.value!r})",
        )

    if (
        a_q.unit == Unit.TOKENS
        and a_q.tokenizer_id is not None
        and b_q.tokenizer_id is not None
        and a_q.tokenizer_id != b_q.tokenizer_id
    ):
        return FieldDiff(
            path=path, outcome=DiffOutcome.SEMANTIC_UNVERIFIABLE, a_value=a_dump, b_value=b_dump,
            rationale=(
                f"both report unit=tokens but tokenizer differs (A={a_q.tokenizer_id!r}, "
                f"B={b_q.tokenizer_id!r}); token counts are not comparable across tokenizers"
            ),
        )

    if a_q.value == b_q.value:
        return FieldDiff(path=path, outcome=DiffOutcome.EQUAL, a_value=a_dump, b_value=b_dump, rationale="numerically equal, same unit")

    if tolerance:
        denom = max(abs(a_q.value), abs(b_q.value), 1e-9)
        if abs(a_q.value - b_q.value) / denom <= tolerance:
            return FieldDiff(
                path=path, outcome=DiffOutcome.WITHIN_TOLERANCE, a_value=a_dump, b_value=b_dump,
                rationale=f"differs by {abs(a_q.value - b_q.value):g} {a_q.unit.value}, within tolerance {tolerance:g}",
            )

    return FieldDiff(
        path=path, outcome=DiffOutcome.VALUE_DIFF, a_value=a_dump, b_value=b_dump,
        rationale=f"{a_q.value!r} != {b_q.value!r} (same unit {a_q.unit.value})",
    )


def _diff_model_identity(a: CanonicalProfile, b: CanonicalProfile) -> list[FieldDiff]:
    fields = ["name", "version", "endpoint", "provider", "tokenizer_id", "deployment_hash"]
    return [
        _scalar_diff(f"model_identity.{f}", getattr(a.model_identity, f), getattr(b.model_identity, f))
        for f in fields
    ]


def _diff_limits(a: CanonicalProfile, b: CanonicalProfile, tolerances: dict[str, float]) -> list[FieldDiff]:
    out = []
    for f in ["max_input", "max_output", "context_window"]:
        path = f"limits.{f}"
        out.append(_quantity_diff(path, getattr(a.limits, f), getattr(b.limits, f), tolerance=tolerances.get(path)))
    return out


def _diff_truncation(a: CanonicalProfile, b: CanonicalProfile) -> list[FieldDiff]:
    a_t, b_t = a.truncation, b.truncation
    diffs = [
        _scalar_diff("truncation.tokenizer_id", a_t.tokenizer_id, b_t.tokenizer_id),
        _scalar_diff("truncation.boundary_behavior", a_t.boundary_behavior, b_t.boundary_behavior),
    ]

    path = "truncation.unit"
    if a_t.unit == Unit.UNKNOWN or b_t.unit == Unit.UNKNOWN:
        diffs.append(
            FieldDiff(
                path=path, outcome=DiffOutcome.SEMANTIC_UNVERIFIABLE, a_value=a_t.unit.value, b_value=b_t.unit.value,
                rationale="truncation unit unknown on at least one side; boundary comparability cannot be confirmed",
            )
        )
    elif a_t.unit != b_t.unit:
        diffs.append(
            FieldDiff(
                path=path, outcome=DiffOutcome.UNIT_MISMATCH, a_value=a_t.unit.value, b_value=b_t.unit.value,
                rationale=f"truncation measured in different units: A={a_t.unit.value} vs B={b_t.unit.value}",
            )
        )
    else:
        diffs.append(
            FieldDiff(path=path, outcome=DiffOutcome.EQUAL, a_value=a_t.unit.value, b_value=b_t.unit.value, rationale="same truncation unit")
        )

    return diffs


def _diff_tool_calling(a: CanonicalProfile, b: CanonicalProfile) -> list[FieldDiff]:
    fields = ["enabled", "max_tools", "parallel_tool_calls", "tool_choice_default", "format"]
    return [
        _scalar_diff(f"tool_calling.{f}", getattr(a.tool_calling, f), getattr(b.tool_calling, f))
        for f in fields
    ]


def _diff_reasoning(a: CanonicalProfile, b: CanonicalProfile, tolerances: dict[str, float]) -> list[FieldDiff]:
    diffs = [
        _scalar_diff("reasoning.supported", a.reasoning.supported, b.reasoning.supported),
        _scalar_diff("reasoning.mode", a.reasoning.mode, b.reasoning.mode),
        _scalar_diff("reasoning.exposed", a.reasoning.exposed, b.reasoning.exposed),
    ]
    path = "reasoning.budget"
    diffs.append(_quantity_diff(path, a.reasoning.budget, b.reasoning.budget, tolerance=tolerances.get(path)))
    return diffs


def _diff_sampling_defaults(a: CanonicalProfile, b: CanonicalProfile, tolerances: dict[str, float]) -> list[FieldDiff]:
    fields = ["temperature", "top_p", "top_k", "frequency_penalty", "presence_penalty"]
    out = []
    for f in fields:
        path = f"sampling_defaults.{f}"
        out.append(_scalar_diff(path, getattr(a.sampling_defaults, f), getattr(b.sampling_defaults, f), tolerance=tolerances.get(path)))
    return out


def _diff_capabilities(a: CanonicalProfile, b: CanonicalProfile) -> list[FieldDiff]:
    fields = ["streaming", "json_mode", "vision", "function_calling"]
    return [
        _scalar_diff(f"capabilities.{f}", getattr(a.capabilities, f), getattr(b.capabilities, f))
        for f in fields
    ]


def _diff_raw_extras(a: CanonicalProfile, b: CanonicalProfile) -> list[FieldDiff]:
    keys = sorted(set(a.raw_extras) | set(b.raw_extras))
    out = []
    for k in keys:
        path = f"raw_extras.{k}"
        out.append(_scalar_diff(path, a.raw_extras.get(k), b.raw_extras.get(k)))
    return out
