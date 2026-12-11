"""Validation and result construction for provider-attested sound patterns."""

from __future__ import annotations

from ._evidence import Pronunciation, PronunciationPatternCandidate
from ._pipeline import EvidenceState, ProviderResult, WordEvidence
from ._statuses import EvidenceCoverage
from .models import AnalysisStatus, Category, Finding, Granularity


def _candidate_has_alignment(
    candidate: PronunciationPatternCandidate,
    evidence: WordEvidence,
) -> bool:
    if candidate.grapheme_span.end > len(evidence.word.original):
        return False
    pronunciations = tuple(
        pronunciation for pronunciation in evidence.pronunciations.items
        if pronunciation.variant_id == candidate.pronunciation_variant
        and pronunciation.word.casefold() == evidence.word.text
    )
    if len(pronunciations) != 1:
        return False
    pronunciation = pronunciations[0]
    phones = candidate.phoneme_span
    if phones.end > len(pronunciation.phonemes):
        return False
    if candidate.syllable_index is not None:
        if pronunciation.syllabification is None:
            return False
        if candidate.syllable_index >= len(pronunciation.syllabification.syllables):
            return False
        syllable = pronunciation.syllabification.syllables[candidate.syllable_index]
        if phones.start < syllable.start or phones.end > syllable.end:
            return False
    elif candidate.category is not Category.IRREGULAR_WORD:
        return False

    matching_paths = tuple(
        alignment for alignment in evidence.alignments.items
        if alignment.word.casefold() == evidence.word.text
        and alignment.pronunciation_variant == candidate.pronunciation_variant
    )
    if not matching_paths:
        return False
    expected_letters = set(range(candidate.grapheme_span.start, candidate.grapheme_span.end))
    expected_phones = set(range(phones.start, phones.end))
    for alignment in matching_paths:
        letter_positions: set[int] = set()
        phone_indices: set[int] = set()
        for link in alignment.links:
            span = link.grapheme_span
            if span.start < candidate.grapheme_span.end and candidate.grapheme_span.start < span.end:
                if span.start < candidate.grapheme_span.start or span.end > candidate.grapheme_span.end:
                    return False
                letter_positions.update(range(span.start, span.end))
                if link.phoneme_span is not None:
                    phone_indices.update(range(link.phoneme_span.start, link.phoneme_span.end))
        if letter_positions != expected_letters or not expected_phones.issubset(phone_indices):
            return False
    return True


def resolve_pronunciation_patterns(
    evidence: WordEvidence,
    provider_result: ProviderResult[PronunciationPatternCandidate],
    category: Category,
    granularity: Granularity,
) -> tuple[tuple[Finding, ...], EvidenceCoverage]:
    """Validate provider candidates against word, variant, syllable, and alignment."""

    if provider_result.state is EvidenceState.UNCONFIGURED:
        return (), EvidenceCoverage.UNAVAILABLE
    if provider_result.state is EvidenceState.FAILED:
        coverage = (
            EvidenceCoverage.INCOMPLETE
            if provider_result.items else EvidenceCoverage.UNAVAILABLE
        )
    else:
        coverage = EvidenceCoverage.COMPLETE
    if category is Category.IRREGULAR_WORD and not (
        evidence.lexical_entry.state is EvidenceState.RETURNED
        and len(evidence.lexical_entry.items) == 1
        and evidence.lexical_entry.items[0].word.casefold() == evidence.word.text
    ):
        coverage = EvidenceCoverage.UNAVAILABLE

    alignment_coverage = _provider_alignment_coverage(evidence)
    if alignment_coverage is not EvidenceCoverage.COMPLETE and coverage is EvidenceCoverage.COMPLETE:
        coverage = alignment_coverage

    pronunciations: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations.setdefault(pronunciation.variant_id, []).append(pronunciation)
    findings: dict[tuple[object, ...], Finding] = {}
    for candidate in provider_result.items:
        if (
            candidate.category is not category
            or candidate.word.casefold() != evidence.word.text
            or candidate.pronunciation_variant not in pronunciations
            or not _candidate_has_alignment(candidate, evidence)
        ):
            coverage = EvidenceCoverage.INCOMPLETE
            continue
        pronunciation = pronunciations[candidate.pronunciation_variant][0]
        if len(pronunciations[candidate.pronunciation_variant]) != 1:
            coverage = EvidenceCoverage.INCOMPLETE
            continue
        matching_alignments = tuple(
            alignment for alignment in evidence.alignments.items
            if alignment.pronunciation_variant == candidate.pronunciation_variant
        )
        span = candidate.grapheme_span
        finding = Finding(
            category=category,
            granularity=granularity,
            status=AnalysisStatus.SUPPORTED,
            rationale=candidate.rationale,
            span=span,
            matched_text=evidence.word.original[span.start:span.end],
            syllable_index=(
                candidate.syllable_index
                if granularity is Granularity.SYLLABLE else None
            ),
            pronunciation_variant=candidate.pronunciation_variant,
            evidence_sources=tuple(sorted({
                candidate.source,
                pronunciation.source,
                provider_result.provider_id or "",
                *(alignment.source for alignment in matching_alignments),
            })),
            details={
                "pronunciation_profile": pronunciation.profile,
                "phonemes": " ".join(
                    pronunciation.phonemes[index]
                    for index in range(candidate.phoneme_span.start, candidate.phoneme_span.end)
                ),
                **(
                    {"rule_inventory_id": candidate.rule_inventory_id or ""}
                    if category is Category.IRREGULAR_WORD else {}
                ),
            },
        )
        key = (
            candidate.grapheme_span.start,
            candidate.grapheme_span.end,
            candidate.pronunciation_variant,
            candidate.syllable_index,
            candidate.phoneme_span.start,
            candidate.phoneme_span.end,
        )
        findings[key] = finding
    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.pronunciation_variant or "",
        ),
    )), coverage


def _provider_alignment_coverage(evidence: WordEvidence) -> EvidenceCoverage:
    """Local alignment coverage check; category resolver handles mapping details."""

    if (
        evidence.pronunciations.state is not EvidenceState.RETURNED
        or evidence.alignments.state in (EvidenceState.FAILED, EvidenceState.UNCONFIGURED)
        or not evidence.pronunciations.items
        or not evidence.alignments.items
    ):
        return EvidenceCoverage.UNAVAILABLE
    variants: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() != evidence.word.text:
            return EvidenceCoverage.INCOMPLETE
        variants.setdefault(pronunciation.variant_id, []).append(pronunciation)
    if any(len(items) != 1 for items in variants.values()):
        return EvidenceCoverage.INCOMPLETE
    for variant, pronunciations in variants.items():
        paths = tuple(
            alignment for alignment in evidence.alignments.items
            if alignment.pronunciation_variant == variant
            and alignment.word.casefold() == evidence.word.text
        )
        if not paths:
            return EvidenceCoverage.INCOMPLETE
        for alignment in paths:
            letters: set[int] = set()
            phones: set[int] = set()
            for link in alignment.links:
                letters.update(range(link.grapheme_span.start, link.grapheme_span.end))
                if link.phoneme_span is not None:
                    phones.update(range(link.phoneme_span.start, link.phoneme_span.end))
            if letters != set(range(len(evidence.word.original))):
                return EvidenceCoverage.INCOMPLETE
            if phones != set(range(len(pronunciations[0].phonemes))):
                return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE
