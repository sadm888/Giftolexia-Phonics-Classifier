"""Detector for provider-validated inflectional endings."""

from __future__ import annotations

from ._evidence import InflectionCandidate
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


_SUPPORTED_SURFACE_ENDINGS = frozenset({"s", "es", "ed", "ing"})


def _valid_candidate(candidate: InflectionCandidate, evidence: WordEvidence) -> bool:
    """Reject malformed or mismatched provider analyses before making a finding."""

    word = evidence.word
    if candidate.word.casefold() != word.text:
        return False
    if candidate.suffix.casefold() not in _SUPPORTED_SURFACE_ENDINGS:
        return False

    base_span = candidate.base_span
    suffix_span = candidate.suffix_span
    if (
        base_span.start != 0
        or base_span.end <= base_span.start
        or base_span.end != suffix_span.start
        or suffix_span.end != len(word.original)
        or suffix_span.end <= suffix_span.start
    ):
        return False
    if base_span.end > len(word.original) or suffix_span.end > len(word.original):
        return False

    surface_suffix = word.original[suffix_span.start:suffix_span.end]
    return surface_suffix.casefold() == candidate.suffix.casefold()


def detect_inflectional_endings(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return supported suffix findings from morphology-provider evidence.

    This detector never finds endings by substring search. Candidates must
    come from the configured morphology provider with a validated base,
    grammatical function, and source spans. The base spelling may differ
    from its surface span because the provider can account for spelling
    alternations such as dropping final ``e``.
    """

    findings_by_key: dict[tuple[int, int, str, str], Finding] = {}
    for candidate in evidence.inflections.items:
        if not _valid_candidate(candidate, evidence):
            continue

        span = candidate.suffix_span
        key = (span.start, span.end, candidate.inflection, candidate.base.casefold())
        existing = findings_by_key.get(key)
        sources = set(existing.evidence_sources if existing else ())
        sources.add(candidate.source)
        findings_by_key[key] = Finding(
            category=Category.INFLECTIONAL_ENDING,
            granularity=Granularity.WORD,
            status=AnalysisStatus.SUPPORTED,
            span=span,
            matched_text=evidence.word.original[span.start:span.end],
            rationale=candidate.rationale,
            evidence_sources=tuple(sorted(sources)),
            details={
                "base": candidate.base,
                "inflection": candidate.inflection,
                "suffix": candidate.suffix,
            },
        )

    return tuple(sorted(
        findings_by_key.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.details.get("inflection", ""),
            finding.details.get("base", ""),
        ),
    ))
