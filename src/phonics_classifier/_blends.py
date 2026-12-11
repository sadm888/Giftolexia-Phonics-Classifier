"""Evidence-backed consonant blend detection."""

from __future__ import annotations

from ._evidence import (
    GraphemePhonemeAlignment,
    PhonemeKind,
    Pronunciation,
    SyllabificationMethod,
)
from ._patterns import PatternFamily
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _crosses_known_morpheme_boundary(span: Span, evidence: WordEvidence) -> bool:
    """Reject a candidate that bridges a validated suffix or compound edge."""

    for candidate in evidence.inflections.items:
        if candidate.word.casefold() != evidence.word.text:
            continue
        boundary = candidate.suffix_span.start
        if (
            candidate.base_span.start == 0
            and candidate.base_span.end == boundary == candidate.suffix_span.start
            and candidate.suffix_span.end == len(evidence.word.original)
            and span.start < boundary < span.end
        ):
            return True

    for candidate in evidence.compounds.items:
        if candidate.word.casefold() != evidence.word.text:
            continue
        for component in candidate.components[:-1]:
            boundary = component.span.end
            if (
                0 < boundary < len(evidence.word.original)
                and span.start < boundary < span.end
            ):
                return True
    return False


def _candidate_consonant_phones(
    candidate_span: Span,
    alignment: GraphemePhonemeAlignment,
    pronunciation: Pronunciation,
) -> tuple[int, ...] | None:
    """Return consecutive consonant indices covered by the full candidate."""

    if pronunciation.phoneme_kinds is None or pronunciation.syllabification is None:
        return None
    if pronunciation.syllabification.method is SyllabificationMethod.HEURISTIC:
        return None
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
        phone_span = link.phoneme_span
        if (
            phone_span is None
            or phone_span.end <= phone_span.start
            or phone_span.end > len(pronunciation.phonemes)
        ):
            return None
        phoneme_indices.update(range(phone_span.start, phone_span.end))

    expected_characters = set(range(candidate_span.start, candidate_span.end))
    if covered_characters != expected_characters or len(phoneme_indices) < 2:
        return None

    ordered_indices = tuple(sorted(phoneme_indices))
    if ordered_indices != tuple(range(ordered_indices[0], ordered_indices[-1] + 1)):
        return None
    if any(
        pronunciation.phoneme_kinds[index] is not PhonemeKind.CONSONANT
        for index in ordered_indices
    ):
        return None

    syllabification = pronunciation.syllabification
    containing_syllables = tuple(
        syllable_index
        for syllable_index, syllable in enumerate(syllabification.syllables)
        if all(syllable.start <= index < syllable.end for index in ordered_indices)
    )
    if len(containing_syllables) != 1:
        return None
    return ordered_indices


def detect_consonant_blends(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return blend findings when separate consonant sounds are validated.

    A spelling candidate must align to at least two consecutive consonant
    phonemes in one pronunciation-backed syllable. Candidate letters must all
    be covered by pronounced alignment links. Known inflectional and compound
    boundaries cannot be crossed. Provider phoneme labels are not parsed;
    broad phoneme kinds must be explicitly supplied.
    """

    candidates = tuple(
        candidate for candidate in evidence.patterns
        if candidate.family is PatternFamily.CONSONANT_BLEND
    )
    if not candidates or not evidence.alignments.items:
        return ()

    pronunciations_by_variant: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations_by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)

    findings: dict[tuple[int, int, str, tuple[int, ...]], Finding] = {}
    for alignment in evidence.alignments.items:
        variants = pronunciations_by_variant.get(alignment.pronunciation_variant, ())
        if len(variants) != 1 or alignment.word.casefold() != evidence.word.text:
            continue
        pronunciation = variants[0]

        for candidate in candidates:
            span = candidate.original_span
            if _crosses_known_morpheme_boundary(span, evidence):
                continue
            phoneme_indices = _candidate_consonant_phones(span, alignment, pronunciation)
            if phoneme_indices is None:
                continue

            key = (span.start, span.end, pronunciation.variant_id, phoneme_indices)
            existing = findings.get(key)
            sources = set(existing.evidence_sources if existing else ())
            sources.update((alignment.source, pronunciation.source))
            if span.start == 0:
                position = "initial"
            elif span.end == len(evidence.word.original):
                position = "final"
            else:
                position = "medial"

            findings[key] = Finding(
                category=Category.CONSONANT_BLEND,
                granularity=Granularity.SEGMENT,
                status=AnalysisStatus.SUPPORTED,
                span=span,
                matched_text=evidence.word.original[span.start:span.end],
                rationale=(
                    f"The candidate spelling {candidate.spelling!r} aligns to "
                    "consecutive, independently represented consonant phonemes "
                    "within one syllable."
                ),
                pronunciation_variant=pronunciation.variant_id,
                evidence_sources=tuple(sorted(sources)),
                details={
                    "pattern_rule": candidate.rule_id,
                    "position": position,
                    "phonemes": " ".join(
                        pronunciation.phonemes[index] for index in phoneme_indices
                    ),
                },
            )

    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.pronunciation_variant or "",
            finding.details.get("pattern_rule", ""),
        ),
    ))
