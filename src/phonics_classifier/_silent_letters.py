"""Pronunciation-alignment detector for silent letter positions."""

from __future__ import annotations

from ._evidence import GraphemePhonemeAlignment, Pronunciation
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _letter_is_silent_in_alignment(
    position: int,
    alignment: GraphemePhonemeAlignment,
    word_length: int,
) -> bool | None:
    """Return True/False when this alignment explicitly resolves a letter."""

    links = tuple(
        link for link in alignment.links
        if link.grapheme_span.start <= position < link.grapheme_span.end
    )
    if not links:
        return None
    if any(link.grapheme_span.end > word_length for link in links):
        return None
    # Any pronounced link means the letter participates in a grapheme that
    # contributes sound, including a multi-letter digraph.
    if any(link.phoneme_span is not None for link in links):
        return False
    return True


def detect_silent_letters(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return one finding per letter explicitly silent across its alignments.

    All alignments for a pronunciation variant must agree that the position
    has only null phoneme links. A pronounced overlapping grapheme (for
    example, ``sh`` or ``gh`` in ``laugh``) prevents a silent-letter finding.
    Pronunciation variants remain separate.
    """

    if not evidence.alignments.items or not evidence.pronunciations.items:
        return ()

    pronunciations_by_variant: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations_by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)

    alignments_by_variant: dict[str, list[GraphemePhonemeAlignment]] = {}
    for alignment in evidence.alignments.items:
        if alignment.word.casefold() == evidence.word.text:
            alignments_by_variant.setdefault(alignment.pronunciation_variant, []).append(alignment)

    findings: dict[tuple[int, str], Finding] = {}
    for variant_id, variants in pronunciations_by_variant.items():
        alignments = alignments_by_variant.get(variant_id, ())
        if len(variants) != 1 or not alignments:
            continue
        pronunciation = variants[0]

        for position, character in enumerate(evidence.word.original):
            if not character.isalpha():
                continue
            states = tuple(
                _letter_is_silent_in_alignment(
                    position, alignment, len(evidence.word.original)
                )
                for alignment in alignments
            )
            # Missing or conflicting paths do not establish silence.
            if not states or any(state is not True for state in states):
                continue

            span = Span(position, position + 1)
            sources = {pronunciation.source}
            sources.update(alignment.source for alignment in alignments)
            findings[(position, variant_id)] = Finding(
                category=Category.SILENT_LETTER,
                granularity=Granularity.SEGMENT,
                status=AnalysisStatus.SUPPORTED,
                span=span,
                matched_text=character,
                rationale=(
                    "The pronunciation-specific alignment explicitly assigns "
                    "this written letter no independent phoneme contribution, "
                    "with no competing pronounced link."
                ),
                pronunciation_variant=variant_id,
                evidence_sources=tuple(sorted(sources)),
                details={"letter": character},
            )

    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.pronunciation_variant or "",
        ),
    ))
