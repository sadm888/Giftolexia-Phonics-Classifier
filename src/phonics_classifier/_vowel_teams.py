"""Evidence-backed vowel-team detection."""

from __future__ import annotations

from ._evidence import GraphemePhonemeAlignment, PhonemeKind, Pronunciation
from ._patterns import PatternFamily
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _candidate_vowel_phoneme(
    candidate_span: Span,
    alignment: GraphemePhonemeAlignment,
    pronunciation: Pronunciation,
) -> int | None:
    """Return the one aligned vowel phoneme if the full spelling span qualifies.

    Silent portions of a vowel grapheme such as ``gh`` in ``igh`` may have
    null phoneme links. All candidate letters still need explicit alignment,
    and every pronounced link in the span must point to the same single
    provider-classified vowel phoneme.
    """

    if pronunciation.phoneme_kinds is None:
        return None
    overlapping = tuple(
        link for link in alignment.links
        if link.grapheme_span.start < candidate_span.end
        and candidate_span.start < link.grapheme_span.end
    )
    if not overlapping or any(
        link.grapheme_span.start < candidate_span.start
        or link.grapheme_span.end > candidate_span.end
        for link in overlapping
    ):
        return None

    covered_characters: set[int] = set()
    phoneme_indices: set[int] = set()
    for link in overlapping:
        covered_characters.update(range(link.grapheme_span.start, link.grapheme_span.end))
        span = link.phoneme_span
        if span is None:
            continue
        if span.end <= span.start or span.end > len(pronunciation.phonemes):
            return None
        phoneme_indices.update(range(span.start, span.end))

    expected_characters = set(range(candidate_span.start, candidate_span.end))
    if covered_characters != expected_characters or len(phoneme_indices) != 1:
        return None
    phoneme_index = next(iter(phoneme_indices))
    if pronunciation.phoneme_kinds[phoneme_index] is not PhonemeKind.VOWEL:
        return None
    return phoneme_index


def detect_vowel_teams(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return supported vowel-team findings for validated candidate spans.

    Pattern matches alone are not findings. The complete candidate must map
    to one phoneme whose vowel role was explicitly supplied by its
    pronunciation provider. Different pronunciation variants are retained
    separately. Missing phoneme-kind metadata remains unresolved for later
    category status mapping.
    """

    candidates = tuple(
        candidate for candidate in evidence.patterns
        if candidate.family is PatternFamily.VOWEL_GRAPHEME
    )
    if not candidates or not evidence.alignments.items:
        return ()

    pronunciations_by_variant: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations_by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)

    findings: dict[tuple[int, int, str], Finding] = {}
    for alignment in evidence.alignments.items:
        matches = pronunciations_by_variant.get(alignment.pronunciation_variant, ())
        if len(matches) != 1 or alignment.word.casefold() != evidence.word.text:
            continue
        pronunciation = matches[0]
        for candidate in candidates:
            span = candidate.original_span
            phoneme_index = _candidate_vowel_phoneme(span, alignment, pronunciation)
            if phoneme_index is None:
                continue

            key = (span.start, span.end, pronunciation.variant_id)
            existing = findings.get(key)
            sources = set(existing.evidence_sources if existing else ())
            sources.add(alignment.source)
            findings[key] = Finding(
                category=Category.VOWEL_TEAM,
                granularity=Granularity.SEGMENT,
                status=AnalysisStatus.SUPPORTED,
                span=span,
                matched_text=evidence.word.original[span.start:span.end],
                rationale=(
                    f"The candidate vowel spelling {candidate.spelling!r} is "
                    "aligned to one provider-classified vowel phoneme."
                ),
                pronunciation_variant=pronunciation.variant_id,
                evidence_sources=tuple(sorted(sources)),
                details={
                    "pattern_rule": candidate.rule_id,
                    "phoneme": pronunciation.phonemes[phoneme_index],
                },
            )

    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.pronunciation_variant or "",
        ),
    ))
