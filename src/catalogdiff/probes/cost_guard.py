"""Enforces --max-calls / --max-cost so the effect layer can't silently overrun."""

from __future__ import annotations

from catalogdiff.probes.errors import CostGuardExceeded


class CostGuard:
    def __init__(self, max_calls: int | None, max_cost_usd: float | None):
        self.max_calls = max_calls
        self.max_cost_usd = max_cost_usd
        self.calls_made = 0
        self.cost_so_far = 0.0

    def check_before_call(self, estimated_cost: float = 0.0) -> None:
        if self.max_calls is not None and self.calls_made + 1 > self.max_calls:
            raise CostGuardExceeded(
                calls_made=self.calls_made, max_calls=self.max_calls,
                cost_so_far=self.cost_so_far, max_cost=self.max_cost_usd,
            )
        if self.max_cost_usd is not None and self.cost_so_far + estimated_cost > self.max_cost_usd:
            raise CostGuardExceeded(
                calls_made=self.calls_made, max_calls=self.max_calls,
                cost_so_far=self.cost_so_far, max_cost=self.max_cost_usd,
            )

    def record_call(self, actual_cost: float = 0.0) -> None:
        self.calls_made += 1
        self.cost_so_far += actual_cost
