"""Selects and runs probes for the diffs that justify them, and produces CausalFindings."""

from __future__ import annotations

from catalogdiff.differ.types import FieldDiff
from catalogdiff.linker.models import CausalFinding
from catalogdiff.linker.registry import REGISTRY, RegistryEntry
from catalogdiff.probes.backend import ModelBackend
from catalogdiff.probes.cache import ProbeCache
from catalogdiff.probes.config import ProbeConfig
from catalogdiff.probes.cost_guard import CostGuard
from catalogdiff.schema.models import CanonicalProfile


def select_probes(field_diffs: list[FieldDiff]) -> list[tuple[FieldDiff, RegistryEntry]]:
    """Pick which registry entries a set of diffs justifies running, and the
    representative diff to run each with. Each registry entry runs at most
    once even if multiple diffs would match it (e.g. both truncation.unit
    and limits.max_output flag the same underlying cause) — limits.max_output
    is preferred as the representative diff since it carries the numeric
    quantity the probe needs."""
    selected: list[tuple[FieldDiff, RegistryEntry]] = []
    used_entries: set[str] = set()
    ordered = sorted(field_diffs, key=lambda d: 0 if d.path == "limits.max_output" else 1)
    for d in ordered:
        for entry in REGISTRY:
            if entry.name in used_entries:
                continue
            if entry.matches(d):
                selected.append((d, entry))
                used_entries.add(entry.name)
    return selected


def run_linker(
    field_diffs: list[FieldDiff],
    profile_a: CanonicalProfile,
    profile_b: CanonicalProfile,
    backend: ModelBackend,
    config: ProbeConfig,
    cache: ProbeCache,
    cost_guard: CostGuard,
) -> list[CausalFinding]:
    findings: list[CausalFinding] = []
    for d, entry in select_probes(field_diffs):
        findings.append(entry.probe(d, profile_a, profile_b, backend, config, cache, cost_guard))
    return findings
