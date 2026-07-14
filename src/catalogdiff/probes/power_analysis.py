"""Sample-size math for the truncation-boundary probe.

Standard two-proportion test sample-size formula (normal approximation):

    n = (z_alpha/2 * sqrt(2*p_bar*(1-p_bar)) + z_beta * sqrt(p1*(1-p1) + p2*(1-p2)))^2 / (p1 - p2)^2

The default min_n=8 (see probes/config.py) is not calibrated to detect an
arbitrary small effect — it's calibrated to the truncation-rate gap the
bytes-vs-tokens bug class actually produces: a profile whose declared
limit is misinterpreted as bytes truncates on nearly every long-output
task (~0.95), while the correctly-interpreted side rarely does (~0.10).
`required_n_per_group(0.95, 0.10)` is the tested guarantee behind that
default; callers probing for a subtler gap should compute their own N and
raise `min_n` in ProbeConfig accordingly.
"""

from __future__ import annotations

import math

_Z_ALPHA_TWO_SIDED = {
    0.10: 1.6448536269514722,
    0.05: 1.9599639845400545,
    0.01: 2.5758293035489004,
}

_Z_BETA = {
    0.8: 0.8416212335729143,
    0.9: 1.2815515655446004,
    0.95: 1.6448536269514722,
}


def required_n_per_group(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Minimum samples per group to detect a difference between two
    truncation (or other binary-outcome) rates p1 and p2 at the given
    significance level and power, via a two-proportion z-test."""
    if not (0 < p1 < 1 and 0 < p2 < 1):
        raise ValueError("p1 and p2 must be strictly between 0 and 1")
    if p1 == p2:
        raise ValueError("p1 and p2 must differ to compute a required sample size")
    if alpha not in _Z_ALPHA_TWO_SIDED:
        raise ValueError(f"unsupported alpha={alpha}; supported: {sorted(_Z_ALPHA_TWO_SIDED)}")
    if power not in _Z_BETA:
        raise ValueError(f"unsupported power={power}; supported: {sorted(_Z_BETA)}")

    z_alpha = _Z_ALPHA_TWO_SIDED[alpha]
    z_beta = _Z_BETA[power]
    p_bar = (p1 + p2) / 2

    numerator = z_alpha * math.sqrt(2 * p_bar * (1 - p_bar)) + z_beta * math.sqrt(
        p1 * (1 - p1) + p2 * (1 - p2)
    )
    n = (numerator**2) / ((p1 - p2) ** 2)
    return math.ceil(n)
