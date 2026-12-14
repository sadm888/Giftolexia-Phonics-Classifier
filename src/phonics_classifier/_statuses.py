"""Map detector outcomes and evidence coverage to public category results."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping

from .models import (
    AnalysisStatus,
    Category,
    CategoryResult,
    Finding,
    Span,
)


class EvidenceCoverage(str, Enum):
    """Whether a category's required evidence path completed for this word."""

    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class CategoryAssessment:
    """Detector output plus an explicit statement of evidence coverage."""

    category: Category
    findings: tuple[Finding, ...]
    coverage: EvidenceCoverage
    explanation: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.category, Category):
            raise ValueError("CategoryAssessment category must use the Category enum")
        if not isinstance(self.coverage, EvidenceCoverage):
            raise ValueError("CategoryAssessment coverage must use EvidenceCoverage")
        if not isinstance(self.findings, tuple) or any(
            not isinstance(finding, Finding) for finding in self.findings
        ):
            raise TypeError("CategoryAssessment findings must be a tuple of Finding records")
        if self.explanation is not None and not isinstance(self.explanation, str):
            raise TypeError("CategoryAssessment explanation must be a string or None")
        if any(
            finding.category is not self.category
            or finding.status is not AnalysisStatus.SUPPORTED
            for finding in self.findings
        ):
            raise ValueError("CategoryAssessment findings must be supported and match its category")


def _finding_key(finding: Finding) -> tuple[object, ...]:
    span: Span | None = finding.span
    return (
        finding.category.value,
        finding.granularity.value,
        (span.start, span.end) if span else None,
        finding.matched_text,
        finding.syllable_index,
        finding.pronunciation_variant,
        finding.rationale,
        tuple(sorted(finding.evidence_sources)),
        tuple(sorted(finding.details.items())),
    )


def _deduplicate(findings: tuple[Finding, ...]) -> tuple[Finding, ...]:
    unique: dict[tuple[object, ...], Finding] = {}
    for finding in findings:
        unique.setdefault(_finding_key(finding), finding)
    return tuple(sorted(
        unique.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.category.value,
            finding.pronunciation_variant or "",
            finding.rationale,
        ),
    ))


def resolve_category_result(assessment: CategoryAssessment) -> CategoryResult:
    """Resolve one category without turning missing evidence into not-found."""

    findings = _deduplicate(assessment.findings)
    if findings:
        explanation = assessment.explanation
        if explanation is None and assessment.coverage is EvidenceCoverage.INCOMPLETE:
            explanation = "Supported findings exist, but some candidate analyses remain uncertain."
        elif explanation is None and assessment.coverage is EvidenceCoverage.UNAVAILABLE:
            explanation = "Supported findings exist, but additional candidate analyses were unavailable."
        return CategoryResult(
            category=assessment.category,
            status=AnalysisStatus.SUPPORTED,
            findings=findings,
            explanation=explanation,
        )

    if assessment.coverage is EvidenceCoverage.COMPLETE:
        status = AnalysisStatus.NOT_FOUND
        default_explanation = None
    elif assessment.coverage is EvidenceCoverage.INCOMPLETE:
        status = AnalysisStatus.UNCERTAIN
        default_explanation = "Candidate analysis ran, but the available evidence did not resolve it."
    else:
        status = AnalysisStatus.UNAVAILABLE
        default_explanation = "Required analysis evidence or provider was unavailable."

    return CategoryResult(
        category=assessment.category,
        status=status,
        explanation=assessment.explanation or default_explanation,
    )


def build_category_results(
    assessments: Mapping[Category, CategoryAssessment],
    *,
    include_not_found: bool = True,
) -> tuple[CategoryResult, ...]:
    """Return results in stable enum order, marking unassessed categories unavailable.

    When `include_not_found` is false, only definite negative results are
    omitted. Uncertain and unavailable results stay visible to the caller.
    Evidence coverage is supplied explicitly by the analysis orchestration;
    this module does not guess which providers a category requires.
    """

    if not isinstance(include_not_found, bool):
        raise TypeError("include_not_found must be a boolean")
    if any(not isinstance(category, Category) for category in assessments):
        raise ValueError("Assessment mapping keys must use the Category enum")

    results: list[CategoryResult] = []
    for category in Category:
        assessment = assessments.get(category)
        if assessment is None:
            assessment = CategoryAssessment(
                category=category,
                findings=(),
                coverage=EvidenceCoverage.UNAVAILABLE,
                explanation="No detector assessment was supplied for this category.",
            )
        elif assessment.category is not category:
            raise ValueError("Assessment mapping keys must match each assessment category")

        result = resolve_category_result(assessment)
        if not include_not_found and result.status is AnalysisStatus.NOT_FOUND:
            continue
        results.append(result)
    return tuple(results)
