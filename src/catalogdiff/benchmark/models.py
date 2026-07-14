from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from catalogdiff.differ.types import DiffOutcome
from catalogdiff.policy.models import Severity


class BenchmarkCase(BaseModel):
    id: str
    category: str
    description: str
    profile_a: dict[str, Any]
    profile_b: dict[str, Any]

    # Detection cases: the pipeline must find a finding at expect_path
    # matching expect_outcome and expect_severity.
    expect_path: str | None = None
    expect_outcome: DiffOutcome | None = None
    expect_severity: Severity | None = None

    # False-positive-guard cases: the pipeline must NOT produce a CRITICAL
    # finding at expect_path (expect_severity states what it should be instead).
    is_false_positive_guard: bool = False

    # Used only to annotate a miss in the report, per the project's
    # requirement that every miss is categorized by root cause.
    likely_root_cause: str = "semantic_blind_spot"


class CaseResult(BaseModel):
    case_id: str
    category: str
    passed: bool
    detail: str
    is_false_positive_guard: bool


class Miss(BaseModel):
    case_id: str
    category: str
    reason: str
    root_cause_bucket: str


class BenchmarkResult(BaseModel):
    case_results: list[CaseResult]
    recall_per_category: dict[str, float]
    overall_recall: float
    false_positive_rate: float
    misses: list[Miss]

    def to_json(self) -> dict:
        return self.model_dump()

    def to_markdown(self) -> str:
        lines = ["# CatalogDiff Benchmark", ""]
        lines.append(f"- **Overall recall:** {self.overall_recall:.0%}")
        lines.append(f"- **False-positive rate:** {self.false_positive_rate:.0%}")
        lines.append("")
        lines.append("## Recall per category")
        lines.append("")
        for cat, recall in sorted(self.recall_per_category.items()):
            lines.append(f"- `{cat}`: {recall:.0%}")
        lines.append("")
        if self.misses:
            lines.append("## Misses")
            lines.append("")
            for m in self.misses:
                lines.append(f"- `{m.case_id}` ({m.category}, root cause: {m.root_cause_bucket}): {m.reason}")
        else:
            lines.append("## Misses")
            lines.append("")
            lines.append("None.")
        lines.append("")
        lines.append("## Case results")
        lines.append("")
        for cr in self.case_results:
            mark = "PASS" if cr.passed else "FAIL"
            lines.append(f"- [{mark}] `{cr.case_id}` ({cr.category}): {cr.detail}")
        return "\n".join(lines)
