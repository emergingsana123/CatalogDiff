"""Typed diff outcomes and the FieldDiff record.

A pass/fail diff throws away exactly the information that makes a report
actionable: whether two things differ in value, in unit, or in whether they
exist at all. UNIT_MISMATCH and SEMANTIC_UNVERIFIABLE are the reason this
module exists rather than a boolean equals() — they are how the
bytes-vs-tokens bug class and the "we don't actually know" case survive
into the report instead of collapsing into VALUE_DIFF or EQUAL.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel


class DiffOutcome(str, Enum):
    EQUAL = "equal"
    WITHIN_TOLERANCE = "within_tolerance"
    VALUE_DIFF = "value_diff"
    TYPE_DIFF = "type_diff"
    UNIT_MISMATCH = "unit_mismatch"
    SEMANTIC_UNVERIFIABLE = "semantic_unverifiable"
    PRESENT_IN_A_ONLY = "present_in_a_only"
    PRESENT_IN_B_ONLY = "present_in_b_only"


class FieldDiff(BaseModel):
    path: str
    outcome: DiffOutcome
    a_value: Any = None
    b_value: Any = None
    rationale: str

    def __repr__(self) -> str:
        return f"FieldDiff(path={self.path!r}, outcome={self.outcome.value}, rationale={self.rationale!r})"
