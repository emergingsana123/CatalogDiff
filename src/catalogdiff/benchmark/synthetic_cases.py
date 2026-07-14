"""15 synthetic profile-pair cases spanning the mismatch taxonomy this tool
targets. Each case injects exactly one field-level mismatch onto a shared
base profile, so the ground truth (which field, which outcome, which
severity) is unambiguous and human-reviewable.

10 are detection cases (a specific divergence must be found at the
expected severity); 3 are false-positive guards (a divergence that must
NOT escalate to CRITICAL, e.g. a version bump or a value within
tolerance) so the false-positive rate is measured, not just recall.
"""

from __future__ import annotations

from catalogdiff.benchmark.fixtures import make_pair
from catalogdiff.benchmark.models import BenchmarkCase
from catalogdiff.differ.types import DiffOutcome
from catalogdiff.policy.models import Severity

_p1a, _p1b = make_pair(overrides_b={"limits.max_output.unit": "bytes"})
_p2a, _p2b = make_pair(overrides_b={"limits.context_window.unit": "chars"})
_p3a, _p3b = make_pair(overrides_b={"limits.max_input.unit": "bytes"})
_p4a, _p4b = make_pair(overrides_b={"limits.max_output": 8192})
_p5a, _p5b = make_pair(overrides_b={"reasoning.budget": 32000})
_p6a, _p6b = make_pair(overrides_b={"limits.max_output.tokenizer_id": "o200k_base"})
_p7a, _p7b = make_pair(overrides_b={"tool_calling.enabled": False})
_p8a, _p8b = make_pair(overrides_b={"tool_calling.parallel_tool_calls": False})
_p9a, _p9b = make_pair(overrides_b={"reasoning.supported": False})
_p10a, _p10b = make_pair(overrides_a={"custom_quirk": 42}, overrides_b={"custom_quirk": "42"})
_p11a, _p11b = make_pair(overrides_a={"legacy_flag": True})
_p12a, _p12b = make_pair(overrides_b={"sampling_defaults.top_p": 0.5})
_p13a, _p13b = make_pair(overrides_b={"model.deployment_hash": "hash-b"})
_p14a, _p14b = make_pair(overrides_b={"model.version": "2026-02-01"})
_p15a, _p15b = make_pair(overrides_b={"sampling_defaults.temperature": 1.01})

SYNTHETIC_CASES: list[BenchmarkCase] = [
    BenchmarkCase(
        id="unit_mismatch_max_output_bytes_vs_tokens",
        category="unit_mismatch",
        description="Same numeric max_output (8192), one side bytes, one side tokens — the flagship bug class.",
        profile_a=_p1a, profile_b=_p1b,
        expect_path="limits.max_output", expect_outcome=DiffOutcome.UNIT_MISMATCH, expect_severity=Severity.CRITICAL,
        likely_root_cause="semantic_blind_spot",
    ),
    BenchmarkCase(
        id="unit_mismatch_context_window",
        category="unit_mismatch",
        description="Same numeric context_window, one side tokens, one side chars.",
        profile_a=_p2a, profile_b=_p2b,
        expect_path="limits.context_window", expect_outcome=DiffOutcome.UNIT_MISMATCH, expect_severity=Severity.CRITICAL,
        likely_root_cause="semantic_blind_spot",
    ),
    BenchmarkCase(
        id="unit_mismatch_max_input",
        category="unit_mismatch",
        description="Same numeric max_input, one side tokens, one side bytes.",
        profile_a=_p3a, profile_b=_p3b,
        expect_path="limits.max_input", expect_outcome=DiffOutcome.UNIT_MISMATCH, expect_severity=Severity.CRITICAL,
        likely_root_cause="semantic_blind_spot",
    ),
    BenchmarkCase(
        id="semantic_unverifiable_max_output_bare_number",
        category="semantic_unverifiable",
        description="B declares max_output as a bare number with no unit metadata.",
        profile_a=_p4a, profile_b=_p4b,
        expect_path="limits.max_output", expect_outcome=DiffOutcome.SEMANTIC_UNVERIFIABLE, expect_severity=Severity.UNVERIFIABLE,
        likely_root_cause="schema_gap",
    ),
    BenchmarkCase(
        id="semantic_unverifiable_reasoning_budget_bare_number",
        category="semantic_unverifiable",
        description="B declares reasoning.budget as a bare number with no unit metadata.",
        profile_a=_p5a, profile_b=_p5b,
        expect_path="reasoning.budget", expect_outcome=DiffOutcome.SEMANTIC_UNVERIFIABLE, expect_severity=Severity.UNVERIFIABLE,
        likely_root_cause="schema_gap",
    ),
    BenchmarkCase(
        id="semantic_unverifiable_tokenizer_mismatch",
        category="semantic_unverifiable",
        description="Both sides report unit=tokens for max_output but disagree on tokenizer_id.",
        profile_a=_p6a, profile_b=_p6b,
        expect_path="limits.max_output", expect_outcome=DiffOutcome.SEMANTIC_UNVERIFIABLE, expect_severity=Severity.UNVERIFIABLE,
        likely_root_cause="semantic_blind_spot",
    ),
    BenchmarkCase(
        id="tool_calling_enabled_flip",
        category="capability_flip",
        description="Tool calling enabled on A, disabled on B.",
        profile_a=_p7a, profile_b=_p7b,
        expect_path="tool_calling.enabled", expect_outcome=DiffOutcome.VALUE_DIFF, expect_severity=Severity.CRITICAL,
        likely_root_cause="severity_mislabel",
    ),
    BenchmarkCase(
        id="tool_calling_parallel_flip",
        category="capability_flip",
        description="Parallel tool calls supported on A, not on B.",
        profile_a=_p8a, profile_b=_p8b,
        expect_path="tool_calling.parallel_tool_calls", expect_outcome=DiffOutcome.VALUE_DIFF, expect_severity=Severity.CRITICAL,
        likely_root_cause="severity_mislabel",
    ),
    BenchmarkCase(
        id="reasoning_supported_flip",
        category="capability_flip",
        description="Reasoning supported on A, not on B.",
        profile_a=_p9a, profile_b=_p9b,
        expect_path="reasoning.supported", expect_outcome=DiffOutcome.VALUE_DIFF, expect_severity=Severity.CRITICAL,
        likely_root_cause="severity_mislabel",
    ),
    BenchmarkCase(
        id="raw_extras_type_diff",
        category="type_diff",
        description="An unmodeled field is an int on A and a string on B.",
        profile_a=_p10a, profile_b=_p10b,
        expect_path="raw_extras.custom_quirk", expect_outcome=DiffOutcome.TYPE_DIFF, expect_severity=Severity.CRITICAL,
        likely_root_cause="schema_gap",
    ),
    BenchmarkCase(
        id="raw_extras_present_a_only",
        category="present_only",
        description="An unmodeled field exists on A and is entirely absent on B.",
        profile_a=_p11a, profile_b=_p11b,
        expect_path="raw_extras.legacy_flag", expect_outcome=DiffOutcome.PRESENT_IN_A_ONLY, expect_severity=Severity.WARNING,
        likely_root_cause="schema_gap",
    ),
    BenchmarkCase(
        id="sampling_top_p_value_diff",
        category="value_diff",
        description="top_p differs well outside the configured tolerance.",
        profile_a=_p12a, profile_b=_p12b,
        expect_path="sampling_defaults.top_p", expect_outcome=DiffOutcome.VALUE_DIFF, expect_severity=Severity.WARNING,
        likely_root_cause="severity_mislabel",
    ),
    BenchmarkCase(
        id="deployment_hash_diff_fp_guard",
        category="fp_guard",
        description="Deployment hash always differs across redeploys and must not be CRITICAL.",
        profile_a=_p13a, profile_b=_p13b,
        expect_path="model_identity.deployment_hash", expect_outcome=DiffOutcome.VALUE_DIFF, expect_severity=Severity.COSMETIC,
        is_false_positive_guard=True,
        likely_root_cause="severity_mislabel",
    ),
    BenchmarkCase(
        id="version_string_diff_fp_guard",
        category="fp_guard",
        description="A version string bump is informational, not behavioral.",
        profile_a=_p14a, profile_b=_p14b,
        expect_path="model_identity.version", expect_outcome=DiffOutcome.VALUE_DIFF, expect_severity=Severity.COSMETIC,
        is_false_positive_guard=True,
        likely_root_cause="severity_mislabel",
    ),
    BenchmarkCase(
        id="temperature_within_tolerance_fp_guard",
        category="fp_guard",
        description="A tiny temperature difference within the configured relative tolerance.",
        profile_a=_p15a, profile_b=_p15b,
        expect_path="sampling_defaults.temperature", expect_outcome=DiffOutcome.WITHIN_TOLERANCE, expect_severity=Severity.COSMETIC,
        is_false_positive_guard=True,
        likely_root_cause="severity_mislabel",
    ),
]
