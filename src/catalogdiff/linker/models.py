from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class CausalFinding(BaseModel):
    """The output of a probe: does a static cause produce a measured effect?

    `confirmed=False` covers two different situations, distinguished by
    `skipped`: the probe ran and found no significant effect (a suspicion
    cleared), or the probe could not be run at all (e.g. no numeric value
    to derive a token budget from). Both are legitimate outcomes; neither
    should be silently dropped from the report.
    """

    cause_field: str
    cause_diff_outcome: str
    probe_name: str
    expected_effect: str
    observed_effect: str
    confirmed: bool
    skipped: bool = False
    skip_reason: str | None = None
    detail: dict[str, Any] = {}
