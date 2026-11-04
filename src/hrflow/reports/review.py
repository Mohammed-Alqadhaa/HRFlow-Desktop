"""Pre-export review (Feature 14): what will be exported and what is still open."""

from __future__ import annotations

from dataclasses import dataclass, field

from hrflow.core.models import Severity, TaskResult


@dataclass
class ReviewSummary:
    stats: dict[str, int]
    files: list[str]
    rules: list[tuple[str, object]]
    errors: int
    reviews: int
    warnings: int
    infos: int
    complete: bool
    warnings_text: list[str] = field(default_factory=list)  # message keys

    @property
    def has_unresolved(self) -> bool:
        return self.errors > 0 or self.reviews > 0

    @property
    def export_status(self) -> str:
        if not self.complete:
            return "export.incomplete"
        if self.has_unresolved:
            return "export.with_unresolved"
        return "export.clean"


def build_review(result: TaskResult) -> ReviewSummary:
    errors = result.count(Severity.ERROR)
    reviews = result.count(Severity.REVIEW)
    warns: list[str] = []
    if not result.complete:
        warns.append("review.warn_incomplete")
    if errors:
        warns.append("review.warn_errors")
    if reviews:
        warns.append("review.warn_reviews")
    stats = dict(result.stats)
    if stats.get("output_records", 0) < stats.get("input_records", 0) and result.task in ("clean",):
        warns.append("review.warn_rows_removed")
    return ReviewSummary(
        stats=stats,
        files=[f"{i.label} ({i.rows} x {i.columns})" for i in result.inputs],
        rules=list(result.rules),
        errors=errors,
        reviews=reviews,
        warnings=result.count(Severity.WARNING),
        infos=result.count(Severity.INFO),
        complete=result.complete,
        warnings_text=warns,
    )
