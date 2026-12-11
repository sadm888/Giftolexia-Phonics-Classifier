"""Detector for provider-validated closed compounds."""

from __future__ import annotations

from ._evidence import CompoundCandidate
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _valid_candidate(candidate: CompoundCandidate, evidence: WordEvidence) -> bool:
    """Require an attested, contiguous decomposition of the complete token."""

    word = evidence.word
    if candidate.word.casefold() != word.text or len(candidate.components) < 2:
        return False

    next_start = 0
    for component in candidate.components:
        span = component.span
        if (
            span.start != next_start
            or span.end <= span.start
            or span.end > len(word.original)
        ):
            return False
        surface = word.original[span.start:span.end]
        if surface.casefold() != component.word.casefold():
            return False
        next_start = span.end

    return next_start == len(word.original)


def detect_compound_words(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return compound findings only from validated provider decompositions.

    The detector does not split arbitrary strings or infer lexical status from
    valid component words. It requires an attested compound candidate whose
    component spans match and cover the complete closed-compound input.
    """

    findings_by_key: dict[tuple[tuple[str, int, int], ...], Finding] = {}
    for candidate in evidence.compounds.items:
        if not _valid_candidate(candidate, evidence):
            continue

        component_signature = tuple(
            (component.word.casefold(), component.span.start, component.span.end)
            for component in candidate.components
        )
        existing = findings_by_key.get(component_signature)
        sources = set(existing.evidence_sources if existing else ())
        sources.add(candidate.source)

        details = {
            "component_count": str(len(candidate.components)),
            "compound_type": "closed",
        }
        for index, component in enumerate(candidate.components, start=1):
            details[f"component_{index}"] = component.word
            details[f"component_{index}_span"] = (
                f"{component.span.start}:{component.span.end}"
            )

        findings_by_key[component_signature] = Finding(
            category=Category.COMPOUND_WORD,
            granularity=Granularity.WORD,
            status=AnalysisStatus.SUPPORTED,
            span=Span(0, len(evidence.word.original)),
            matched_text=evidence.word.original,
            rationale=candidate.rationale,
            evidence_sources=tuple(sorted(sources)),
            details=details,
        )

    return tuple(sorted(
        findings_by_key.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            tuple(
                finding.details.get(f"component_{index}", "")
                for index in range(1, int(finding.details.get("component_count", "0")) + 1)
            ),
        ),
    ))
