"""Tunables for the probe engine: sample size, seeding, cost ceilings.

min_n=8 per profile-side is calibrated against the incident this project
is named for (41.7 vs 21.0 tool calls/task — roughly a 2x rate gap). See
probes/power_analysis.py for the sample-size math and its test for the
guarantee that this default reliably detects a gap of that size.
"""

from __future__ import annotations

from pydantic import BaseModel


class ProbeConfig(BaseModel):
    min_n: int = 8
    n_bootstrap: int = 2000
    seed: int = 0
    model: str = "claude-haiku-4-5-20251001"
    max_calls: int | None = 200
    max_cost_usd: float | None = 5.0
    avg_bytes_per_token: float = 4.0
    avg_chars_per_token: float = 4.0
    cache_path: str | None = None  # None = default location under ~/.cache/catalogdiff
