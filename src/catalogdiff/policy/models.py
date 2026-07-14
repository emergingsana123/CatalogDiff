"""Severity model and policy configuration.

Raw diffs are noise; severity is what turns "12 discrepancies found" into
"1 thing that must block the ship." Tiers (not a single pass/fail line)
let CRITICAL optimize for recall and WARNING optimize for precision.
UNVERIFIABLE is deliberately its own tier, never folded into COSMETIC,
per the project's governing rule that unconfirmable equivalence is a real
risk, not noise.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from catalogdiff.differ.types import DiffOutcome, FieldDiff


class Severity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    COSMETIC = "cosmetic"
    UNVERIFIABLE = "unverifiable"


class FieldOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    severity: Severity
    reason: str
    outcomes: list[DiffOutcome] | None = None  # None = applies regardless of outcome


class AllowlistEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    reason: str


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = "0.1.0"
    outcome_severity: dict[DiffOutcome, Severity | None] = Field(default_factory=dict)
    field_overrides: list[FieldOverride] = Field(default_factory=list)
    tolerances: dict[str, float] = Field(default_factory=dict)
    allowlist: list[AllowlistEntry] = Field(default_factory=list)


class AnnotatedDiff(BaseModel):
    field_diff: FieldDiff
    severity: Severity | None
    policy_rule: str

    @property
    def path(self) -> str:
        return self.field_diff.path

    @property
    def outcome(self) -> DiffOutcome:
        return self.field_diff.outcome
