"""Evidence-backed consonant digraph detection."""

from __future__ import annotations

from ._evidence import GraphemePhonemeAlignment, Pronunciation
from ._patterns import PatternFamily
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _candidate_phoneme_index(
    candidate_span: Span,
    alignment: GraphemePhonemeAlignment,
    pronunciation: Pronunciation,
) -> int | None:
    """Check that the candidate letters align together to one phoneme.

    Links may describe the whole digraph or its individual letters. The full
    candidate span must be covered, no linked segment may extend outside it,
    and all pronounced links must point to the same single phoneme index.
    This prevents a nested match such as ``ch`` inside ``tch`` from being
    treated as a digraph when the alignment assigns the full trigraph.
    """

    overlapping = tuple(
        link for link in alignment.links
        if link.grapheme_span.start < candidate_span.end
        and candidate_span.start < link.grapheme_span.end
    )
    if not overlapping or any(
        link.grapheme_span.start < candidate_span.start
        or link.grapheme_span.end > candidate_span.end
        or link.phoneme_span is None
        for link in overlapping
    ):
        return None

    covered_characters: set[int] = set()
    phoneme_indices: set[int] = set()
    for link in overlapping:
        covered_characters.update(range(link.grapheme_span.start, link.grapheme_span.end))
        span = link.phoneme_span
        if (
            span is None
            or span.end <= span.start
            or span.end > len(pronunciation.phonemes)
        ):
            return None
        phoneme_indices.update(range(span.start, span.end))

    expected_characters = set(range(candidate_span.start, candidate_span.end))
    if covered_characters != expected_characters or len(phoneme_indices) != 1:
        return None
    return next(iter(phoneme_indices))


def detect_consonant_digraphs(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return supported consonant-digraph occurrences from collected evidence.

    Spelling matches alone are not findings. A candidate is confirmed only
    when a pronunciation-specific alignment shows that its complete spelling
    span contributes to one phoneme. Findings remain variant-specific. This
    function returns only confirmed findings; later status mapping must use
    candidate/provider availability to distinguish uncertain or unavailable
    cases from ``not_found``.
    """

    candidates = tuple(
        candidate for candidate in evidence.patterns
        if candidate.family is PatternFamily.CONSONANT_DIGRAPH
    )
    if not candidates or not evidence.alignments.items:
        return ()

    pronunciations_by_variant: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations_by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)

    confirmed: dict[tuple[int, int, str], Finding] = {}
    for alignment in evidence.alignments.items:
        matching_pronunciations = pronunciations_by_variant.get(
            alignment.pronunciation_variant, ()
        )
        # Ambiguous variant IDs or mismatched words cannot safely identify
        # which pronunciation's phoneme indices the alignment refers to.
        if len(matching_pronunciations) != 1 or alignment.word.casefold() != evidence.word.text:
            continue
        pronunciation = matching_pronunciations[0]
        for candidate in candidates:
            span = candidate.original_span
            phoneme_index = _candidate_phoneme_index(span, alignment, pronunciation)
            if phoneme_index is None:
                continue

            key = (span.start, span.end, pronunciation.variant_id)
            existing = confirmed.get(key)
            sources = set(existing.evidence_sources if existing else ())
            sources.add(alignment.source)
            confirmed[key] = Finding(
                category=Category.CONSONANT_DIGRAPH,
                granularity=Granularity.SEGMENT,
                status=AnalysisStatus.SUPPORTED,
                span=span,
                matched_text=evidence.word.original[span.start:span.end],
                rationale=(
                    f"The candidate spelling {candidate.spelling!r} is aligned "
                    "as a complete unit to one phoneme."
                ),
                pronunciation_variant=pronunciation.variant_id,
                evidence_sources=tuple(sorted(sources)),
                details={
                    "pattern_rule": candidate.rule_id,
                    "phoneme": pronunciation.phonemes[phoneme_index],
                },
            )

    return tuple(sorted(
        confirmed.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.pronunciation_variant or "",
        ),
    ))
