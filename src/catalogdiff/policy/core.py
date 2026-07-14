"""Loads severity policy from YAML and applies it to a list of FieldDiffs."""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from catalogdiff.differ.types import FieldDiff
from catalogdiff.policy.models import AnnotatedDiff, Policy, Severity


def _default_policy_dict() -> dict[str, Any]:
    text = resources.files("catalogdiff.policy").joinpath("default_policy.yaml").read_text()
    return yaml.safe_load(text)


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if key in ("outcome_severity", "tolerances") and isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = {**merged[key], **value}
        else:
            merged[key] = value
    return merged


def load_default() -> Policy:
    return Policy(**_default_policy_dict())


def load(path: str | Path | None = None) -> Policy:
    """Load a policy, merging a user-supplied YAML file over the built-in defaults.

    `outcome_severity` and `tolerances` are merged key-by-key so a user file
    can tune a single tolerance without restating the whole map.
    `field_overrides` and `allowlist`, if present in the user file, replace
    the defaults wholesale (they are ordered lists where prepending matters).
    """
    default_dict = _default_policy_dict()
    if path is None:
        return Policy(**default_dict)
    with open(path, "r") as f:
        user_dict = yaml.safe_load(f) or {}
    return Policy(**_merge(default_dict, user_dict))


def _path_matches(path: str, pattern: str) -> bool:
    if pattern.endswith(".*"):
        prefix = pattern[:-1]  # keep trailing "."
        return path.startswith(prefix)
    return path == pattern


def apply(diffs: list[FieldDiff], policy: Policy) -> list[AnnotatedDiff]:
    """Annotate each FieldDiff with a severity and the policy rule that produced it."""
    from catalogdiff.differ.types import DiffOutcome

    annotated: list[AnnotatedDiff] = []
    for d in diffs:
        if d.outcome == DiffOutcome.EQUAL:
            annotated.append(AnnotatedDiff(field_diff=d, severity=None, policy_rule="equal_no_finding"))
            continue

        allow_match = next((e for e in policy.allowlist if _path_matches(d.path, e.path)), None)
        if allow_match is not None:
            annotated.append(
                AnnotatedDiff(
                    field_diff=d,
                    severity=Severity.COSMETIC,
                    policy_rule=f"allowlist:{allow_match.path} ({allow_match.reason})",
                )
            )
            continue

        override_match = next(
            (
                ov
                for ov in policy.field_overrides
                if _path_matches(d.path, ov.path) and (ov.outcomes is None or d.outcome in ov.outcomes)
            ),
            None,
        )
        if override_match is not None:
            annotated.append(
                AnnotatedDiff(
                    field_diff=d,
                    severity=override_match.severity,
                    policy_rule=f"field_override:{override_match.path} ({override_match.reason})",
                )
            )
            continue

        severity = policy.outcome_severity.get(d.outcome)
        annotated.append(AnnotatedDiff(field_diff=d, severity=severity, policy_rule=f"outcome_default:{d.outcome.value}"))

    return annotated
