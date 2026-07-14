"""The cause->effect registry: config field signature -> the probe that confirms it.

Adding a new mismatch class is adding one entry here (a match predicate +
a probe function), which is what keeps the differ and the probe engine
decoupled — the differ doesn't know probes exist, and probes don't know
which diffs matter until the registry says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from catalogdiff.differ.types import DiffOutcome, FieldDiff
from catalogdiff.linker.models import CausalFinding
from catalogdiff.probes import reasoning_invocation_probe, tool_call_rate_probe, truncation_probe
from catalogdiff.probes.backend import ModelBackend
from catalogdiff.probes.cache import ProbeCache
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.cost_guard import CostGuard
from catalogdiff.schema.models import CanonicalProfile

ProbeFn = Callable[
    [FieldDiff, CanonicalProfile, CanonicalProfile, ModelBackend, ProbeConfig, ProbeCache, CostGuard],
    CausalFinding,
]


@dataclass(frozen=True)
class RegistryEntry:
    name: str
    matches: Callable[[FieldDiff], bool]
    probe: ProbeFn


_MEANINGFUL_OUTCOMES = {
    DiffOutcome.VALUE_DIFF,
    DiffOutcome.TYPE_DIFF,
    DiffOutcome.PRESENT_IN_A_ONLY,
    DiffOutcome.PRESENT_IN_B_ONLY,
    DiffOutcome.UNIT_MISMATCH,
    DiffOutcome.SEMANTIC_UNVERIFIABLE,
}

_TOOL_CALLING_PATHS = {"tool_calling.enabled", "tool_calling.tool_choice_default", "tool_calling.parallel_tool_calls"}
_REASONING_PATHS = {"reasoning.supported", "reasoning.mode"}


def _matches_truncation_unit(d: FieldDiff) -> bool:
    return d.path in ("truncation.unit", "limits.max_output") and d.outcome in (
        DiffOutcome.UNIT_MISMATCH,
        DiffOutcome.SEMANTIC_UNVERIFIABLE,
    )


def _matches_tool_calling(d: FieldDiff) -> bool:
    return d.path in _TOOL_CALLING_PATHS and d.outcome in _MEANINGFUL_OUTCOMES


def _matches_reasoning(d: FieldDiff) -> bool:
    return d.path in _REASONING_PATHS and d.outcome in _MEANINGFUL_OUTCOMES


REGISTRY: list[RegistryEntry] = [
    RegistryEntry(
        name=truncation_probe.PROBE_NAME,
        matches=_matches_truncation_unit,
        probe=truncation_probe.run,
    ),
    RegistryEntry(
        name=tool_call_rate_probe.PROBE_NAME,
        matches=_matches_tool_calling,
        probe=tool_call_rate_probe.run,
    ),
    RegistryEntry(
        name=reasoning_invocation_probe.PROBE_NAME,
        matches=_matches_reasoning,
        probe=reasoning_invocation_probe.run,
    ),
]
