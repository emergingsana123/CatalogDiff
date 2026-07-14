from __future__ import annotations

import pytest

from catalogdiff.probes.errors import UnknownModelPricingError
from catalogdiff.probes.pricing import estimate_cost_usd


def test_estimate_cost_matches_known_haiku_rates():
    # 1,000,000 input tokens @ $1/MTok + 1,000,000 output tokens @ $5/MTok
    cost = estimate_cost_usd("claude-haiku-4-5-20251001", 1_000_000, 1_000_000)
    assert cost == pytest.approx(6.0)


def test_estimate_cost_scales_linearly():
    cost_small = estimate_cost_usd("claude-haiku-4-5-20251001", 100, 100)
    cost_large = estimate_cost_usd("claude-haiku-4-5-20251001", 1000, 1000)
    assert cost_large == pytest.approx(cost_small * 10)


def test_estimate_cost_zero_tokens_is_free():
    assert estimate_cost_usd("claude-haiku-4-5-20251001", 0, 0) == 0.0


def test_unknown_model_raises_instead_of_silently_pricing_at_zero():
    with pytest.raises(UnknownModelPricingError) as exc_info:
        estimate_cost_usd("some-model-nobody-priced", 100, 100)
    assert "some-model-nobody-priced" in str(exc_info.value)
