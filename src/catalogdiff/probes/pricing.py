"""Known per-model token pricing, for real-dollar cost accounting in the
probe engine's cost guard.

Prices are USD per million tokens, base (non-batch, non-cached) rates.
Source: https://platform.claude.com/docs/en/about-claude/pricing (verified
2026-07-13, cross-checked against a second independent source).

An unpriced model is a fail-loud error, not a silent $0 estimate — a cost
guard that can't price a call isn't guarding anything.
"""

from __future__ import annotations

from pydantic import BaseModel

from catalogdiff.probes.errors import UnknownModelPricingError


class ModelPricing(BaseModel):
    input_per_mtok: float
    output_per_mtok: float


PRICING: dict[str, ModelPricing] = {
    "claude-haiku-4-5-20251001": ModelPricing(input_per_mtok=1.0, output_per_mtok=5.0),
    "claude-haiku-4-5": ModelPricing(input_per_mtok=1.0, output_per_mtok=5.0),
    "claude-sonnet-5": ModelPricing(input_per_mtok=2.0, output_per_mtok=10.0),
    "claude-opus-4-8": ModelPricing(input_per_mtok=5.0, output_per_mtok=25.0),
}

# Anthropic's own rule of thumb (see pricing docs FAQ): ~4 characters, or
# ~0.75 words, per token. Used only for the pre-call cost estimate before
# a real token count is available.
CHARS_PER_TOKEN_ESTIMATE = 4.0


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pricing = PRICING.get(model)
    if pricing is None:
        raise UnknownModelPricingError(model, known_models=sorted(PRICING))
    return (input_tokens / 1_000_000) * pricing.input_per_mtok + (output_tokens / 1_000_000) * pricing.output_per_mtok
