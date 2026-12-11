"""Pronunciation-backed CVC and CVCC syllable shape detection."""

from __future__ import annotations

from ._evidence import (
    GraphemePhonemeAlignment,
    PhonemeKind,
    Pronunciation,
    SyllabificationMethod,
)
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _shape_for_syllable(
    syllable_index: int,
    pronunciation: Pronunciation,
    alignment: GraphemePhonemeAlignment,
    word_length: int,
) -> tuple[Category, Span, tuple[int, ...]] | None:
    """Return category, spelling span, and phoneme indices for an exact shape."""

    syllabification = pronunciation.syllabification
    kinds = pronunciation.phoneme_kinds
    if syllabification is None or kinds is None:
        return None
    syllable = syllabification.syllables[syllable_index]
    indices = tuple(range(syllable.start, syllable.end))
    if len(indices) == 3 and tuple(kinds[index] for index in indices) == (
        PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT
    ):
        category = Category.CVC
    elif len(indices) == 4 and tuple(kinds[index] for index in indices) == (
        PhonemeKind.CONSONANT, PhonemeKind.VOWEL,
        PhonemeKind.CONSONANT, PhonemeKind.CONSONANT,
    ):
        category = Category.CVCC
    else:
        return None

    graphemes: set[int] = set()
    for phone_index in indices:
        links = tuple(
            link for link in alignment.links
            if link.phoneme_span is not None
            and link.phoneme_span.start <= phone_index < link.phoneme_span.end
        )
        if not links:
            return None
        # A single alignment link must not straddle a syllable boundary.
        if any(
            link.phoneme_span.start < syllable.start
            or link.phoneme_span.end > syllable.end
            for link in links
            if link.phoneme_span is not None
        ):
            return None
        for link in links:
            graphemes.update(range(link.grapheme_span.start, link.grapheme_span.end))
    if not graphemes or max(graphemes) >= word_length:
        return None
    ordered = sorted(graphemes)
    if ordered != list(range(ordered[0], ordered[-1] + 1)):
        return None
    return category, Span(ordered[0], ordered[-1] + 1), indices


def detect_syllable_shapes(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Find exact C-V-C and C-V-C-C phoneme sequences within syllables.

    Shape labels are based on provider-classified phonemes, not spelling
    letters. Confirmed findings require non-heuristic syllable boundaries and
    a pronunciation-specific alignment. Vowel length is not part of the
    project's initial CVC/CVCC membership rule.
    """

    pronunciations: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations.setdefault(pronunciation.variant_id, []).append(pronunciation)

    findings: dict[tuple[Category, int, int, str], Finding] = {}
    for alignment in evidence.alignments.items:
        variants = pronunciations.get(alignment.pronunciation_variant, ())
        if alignment.word.casefold() != evidence.word.text or len(variants) != 1:
            continue
        pronunciation = variants[0]
        if (
            pronunciation.syllabification is None
            or pronunciation.phoneme_kinds is None
            or pronunciation.syllabification.method is SyllabificationMethod.HEURISTIC
        ):
            continue
        for syllable_index, _ in enumerate(pronunciation.syllabification.syllables):
            shape = _shape_for_syllable(
                syllable_index, pronunciation, alignment, len(evidence.word.original)
            )
            if shape is None:
                continue
            category, span, phone_indices = shape
            key = (category, span.start, span.end, pronunciation.variant_id)
            existing = findings.get(key)
            sources = set(existing.evidence_sources if existing else ())
            sources.update((pronunciation.source, alignment.source,
                            pronunciation.syllabification.source))
            findings[key] = Finding(
                category=category,
                granularity=Granularity.SYLLABLE,
                status=AnalysisStatus.SUPPORTED,
                span=span,
                matched_text=evidence.word.original[span.start:span.end],
                syllable_index=syllable_index,
                pronunciation_variant=pronunciation.variant_id,
                evidence_sources=tuple(sorted(sources)),
                rationale=(
                    f"This pronunciation has an exact {category.value.upper()} "
                    "consonant-vowel-consonant phoneme sequence in this syllable."
                ),
                details={
                    "phonemes": " ".join(pronunciation.phonemes[index] for index in phone_indices),
                    "syllabification_method": pronunciation.syllabification.method.value,
                },
            )

    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.category.value,
            finding.pronunciation_variant or "",
        ),
    ))
