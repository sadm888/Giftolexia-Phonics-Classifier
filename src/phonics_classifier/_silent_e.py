"""Detector for provider-validated final-e spelling patterns."""

from __future__ import annotations

from ._evidence import (
    GraphemePhonemeAlignment,
    PhonemeKind,
    Pronunciation,
    SilentEPatternCandidate,
    SilentERelation,
)
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _links_covering_span(
    span: Span,
    alignment: GraphemePhonemeAlignment,
    pronunciation: Pronunciation,
    *,
    required_kind: PhonemeKind | None,
    allow_null: bool,
) -> bool:
    overlapping = tuple(
        link for link in alignment.links
        if link.grapheme_span.start < span.end
        and span.start < link.grapheme_span.end
    )
    if not overlapping or any(
        link.grapheme_span.start < span.start
        or link.grapheme_span.end > span.end
        for link in overlapping
    ):
        return False

    covered_characters: set[int] = set()
    phoneme_indices: set[int] = set()
    for link in overlapping:
        covered_characters.update(range(link.grapheme_span.start, link.grapheme_span.end))
        phone_span = link.phoneme_span
        if phone_span is None:
            if not allow_null:
                return False
            continue
        if (
            pronunciation.phoneme_kinds is None
            or phone_span.end <= phone_span.start
            or phone_span.end > len(pronunciation.phonemes)
        ):
            return False
        indices = range(phone_span.start, phone_span.end)
        if required_kind is not None and any(
            pronunciation.phoneme_kinds[index] is not required_kind
            for index in indices
        ):
            return False
        phoneme_indices.update(indices)

    if covered_characters != set(range(span.start, span.end)):
        return False
    if required_kind is not None and not phoneme_indices:
        return False
    return True


def _final_e_is_silent(
    silent_e_span: Span,
    alignments: tuple[GraphemePhonemeAlignment, ...],
) -> bool:
    if not alignments:
        return False
    for alignment in alignments:
        links = tuple(
            link for link in alignment.links
            if link.grapheme_span.start < silent_e_span.end
            and silent_e_span.start < link.grapheme_span.end
        )
        if not links or any(
            link.grapheme_span.start < silent_e_span.start
            or link.grapheme_span.end > silent_e_span.end
            or link.phoneme_span is not None
            for link in links
        ):
            return False
        covered = {
            position
            for link in links
            for position in range(link.grapheme_span.start, link.grapheme_span.end)
        }
        if covered != set(range(silent_e_span.start, silent_e_span.end)):
            return False
    return True


def _valid_candidate(
    candidate: SilentEPatternCandidate,
    evidence: WordEvidence,
    pronunciation: Pronunciation,
    alignments: tuple[GraphemePhonemeAlignment, ...],
) -> bool:
    original = evidence.word.original
    if candidate.word.casefold() != evidence.word.text:
        return False
    if candidate.pronunciation_variant != pronunciation.variant_id:
        return False
    if not (
        0 <= candidate.vowel_span.start < candidate.vowel_span.end
        and candidate.vowel_span.end == candidate.consonant_span.start
        and candidate.consonant_span.start < candidate.consonant_span.end
        and candidate.consonant_span.end == candidate.silent_e_span.start
        and candidate.silent_e_span.end == len(original)
    ):
        return False
    if original[candidate.silent_e_span.start:candidate.silent_e_span.end].casefold() != "e":
        return False
    if candidate.relation is SilentERelation.SOFT_CONSONANT and not any(
        letter in "cg"
        for letter in original[candidate.consonant_span.start:candidate.consonant_span.end].casefold()
    ):
        return False
    if pronunciation.phoneme_kinds is None:
        return False

    for alignment in alignments:
        if not _links_covering_span(
            candidate.vowel_span,
            alignment,
            pronunciation,
            required_kind=PhonemeKind.VOWEL,
            allow_null=False,
        ):
            return False
        if not _links_covering_span(
            candidate.consonant_span,
            alignment,
            pronunciation,
            required_kind=PhonemeKind.CONSONANT,
            allow_null=False,
        ):
            return False

    return _final_e_is_silent(candidate.silent_e_span, alignments)


def detect_silent_e_patterns(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return supported VCe-pattern findings from provider-validated relations.

    A silent final ``e`` alone is insufficient. The optional provider must
    identify its relation to the preceding vowel/consonant spans, and the
    detector cross-checks those spans against pronunciation-specific
    alignments. This separates ordinary long-vowel VCe patterns, softening
    effects, and documented non-long-vowel exceptions.
    """

    candidates = evidence.silent_e_patterns.items
    if not candidates or not evidence.alignments.items:
        return ()

    pronunciations_by_variant: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations_by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)
    alignments_by_variant: dict[str, list[GraphemePhonemeAlignment]] = {}
    for alignment in evidence.alignments.items:
        if alignment.word.casefold() == evidence.word.text:
            alignments_by_variant.setdefault(alignment.pronunciation_variant, []).append(alignment)

    findings: dict[tuple[int, int, str, str], Finding] = {}
    for candidate in candidates:
        variant_id = candidate.pronunciation_variant
        pronunciations = pronunciations_by_variant.get(variant_id, ())
        alignments = tuple(alignments_by_variant.get(variant_id, ()))
        if len(pronunciations) != 1 or not alignments:
            continue
        pronunciation = pronunciations[0]
        if not _valid_candidate(candidate, evidence, pronunciation, alignments):
            continue

        start = candidate.vowel_span.start
        end = candidate.silent_e_span.end
        key = (start, end, variant_id, candidate.relation.value)
        existing = findings.get(key)
        sources = set(existing.evidence_sources if existing else ())
        sources.update((candidate.source, pronunciation.source))
        sources.update(alignment.source for alignment in alignments)
        findings[key] = Finding(
            category=Category.SILENT_E,
            granularity=Granularity.SEGMENT,
            status=AnalysisStatus.SUPPORTED,
            span=Span(start, end),
            matched_text=evidence.word.original[start:end],
            rationale=candidate.rationale,
            pronunciation_variant=variant_id,
            evidence_sources=tuple(sorted(sources)),
            details={
                "relation": candidate.relation.value,
                "vowel_span": f"{candidate.vowel_span.start}:{candidate.vowel_span.end}",
                "consonant_span": (
                    f"{candidate.consonant_span.start}:{candidate.consonant_span.end}"
                ),
                "silent_e_span": (
                    f"{candidate.silent_e_span.start}:{candidate.silent_e_span.end}"
                ),
            },
        )

    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.pronunciation_variant or "",
            finding.details.get("relation", ""),
        ),
    ))
