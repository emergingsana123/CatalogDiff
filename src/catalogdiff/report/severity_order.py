"""Single source of truth for severity ordering, used by both report display
and --fail-on gating so the two never disagree with each other.

Ascending rank: COSMETIC < UNVERIFIABLE < WARNING < CRITICAL. Report
sections are shown in descending rank (CRITICAL first); --fail-on LEVEL
fails the gate if any finding's rank is >= rank(LEVEL), so --fail-on
critical is the loosest gate and --fail-on cosmetic is the strictest.
"""

from __future__ import annotations

from catalogdiff.policy.models import Severity

SEVERITY_RANK: dict[Severity, int] = {
    Severity.COSMETIC: 0,
    Severity.UNVERIFIABLE: 1,
    Severity.WARNING: 2,
    Severity.CRITICAL: 3,
}

DISPLAY_ORDER: list[Severity] = [Severity.CRITICAL, Severity.WARNING, Severity.UNVERIFIABLE, Severity.COSMETIC]
