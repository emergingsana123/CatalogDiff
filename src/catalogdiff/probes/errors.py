from __future__ import annotations


class ProbeError(Exception):
    """Base class for probe-engine errors."""


class CredentialsMissingError(ProbeError):
    """Raised when --probe is used but no model-call credentials are available.

    Per project policy, probe credentials come from env/secret store only,
    never files or code, and this must fail fast with a clear message
    rather than attempting a call and getting an opaque auth error.
    """

    def __init__(self, env_var: str):
        self.env_var = env_var
        super().__init__(
            f"--probe requires model-call credentials but {env_var} is not set. "
            f"Export {env_var} and retry, or omit --probe to run the static-only gate."
        )


class UnknownModelPricingError(ProbeError):
    """Raised when --probe targets a model with no known price per token.

    A cost guard that silently prices an unknown model at $0 isn't
    guarding anything — this must fail loud instead, per the same
    fail-fast philosophy as CredentialsMissingError.
    """

    def __init__(self, model: str, *, known_models: list[str]):
        self.model = model
        self.known_models = known_models
        super().__init__(
            f"no known pricing for model {model!r}; cannot enforce --max-cost. "
            f"Known models: {known_models}. Add pricing in probes/pricing.py or use --max-calls only."
        )


class CostGuardExceeded(ProbeError):
    """Raised when a run would exceed --max-calls / --max-cost.

    Raised BEFORE the call that would exceed the ceiling is made, so
    partial results already gathered are preserved and returned intact.
    """

    def __init__(self, *, calls_made: int, max_calls: int | None, cost_so_far: float, max_cost: float | None):
        self.calls_made = calls_made
        self.max_calls = max_calls
        self.cost_so_far = cost_so_far
        self.max_cost = max_cost
        super().__init__(
            f"aborting before exceeding cost guard: calls_made={calls_made} max_calls={max_calls} "
            f"cost_so_far=${cost_so_far:.4f} max_cost=${max_cost}"
        )
