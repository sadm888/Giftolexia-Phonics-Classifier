"""Pronunciation-backed closed/open, consonant-le, and word syllable labels."""

from __future__ import annotations

from ._evidence import (
    AlignmentLink,
    GraphemePhonemeAlignment,
    PhonemeFeature,
    PhonemeKind,
    Pronunciation,
    SyllabificationMethod,
)
from ._pipeline import WordEvidence
from .models import AnalysisStatus, Category, Finding, Granularity, Span


def _phone_span_to_letters(
    pronunciation: Pronunciation,
    alignment: GraphemePhonemeAlignment,
    syllable_index: int,
    word_length: int,
) -> Span | None:
    """Map one complete syllable's phonemes to a contiguous spelling span."""

    syllabification = pronunciation.syllabification
    if syllabification is None:
        return None
    syllable = syllabification.syllables[syllable_index]
    positions: set[int] = set()
    for phone_index in range(syllable.start, syllable.end):
        links = tuple(
            link for link in alignment.links
            if link.phoneme_span is not None
            and link.phoneme_span.start <= phone_index < link.phoneme_span.end
        )
        if not links or any(
            link.phoneme_span is None
            or link.phoneme_span.start < syllable.start
            or link.phoneme_span.end > syllable.end
            for link in links
        ):
            return None
        for link in links:
            positions.update(range(link.grapheme_span.start, link.grapheme_span.end))
    if not positions or min(positions) < 0 or max(positions) >= word_length:
        return None
    ordered = sorted(positions)
    if ordered != list(range(ordered[0], ordered[-1] + 1)):
        return None
    return Span(ordered[0], ordered[-1] + 1)


def _finding(
    evidence: WordEvidence,
    pronunciation: Pronunciation,
    alignment: GraphemePhonemeAlignment,
    category: Category,
    syllable_index: int,
    span: Span,
    phones: tuple[int, ...],
    rationale: str,
) -> Finding:
    syllabification = pronunciation.syllabification
    assert syllabification is not None
    return Finding(
        category=category,
        granularity=Granularity.SYLLABLE,
        status=AnalysisStatus.SUPPORTED,
        rationale=rationale,
        span=span,
        matched_text=evidence.word.original[span.start:span.end],
        syllable_index=syllable_index,
        pronunciation_variant=pronunciation.variant_id,
        evidence_sources=tuple(sorted({
            pronunciation.source, alignment.source, syllabification.source,
        })),
        details={
            "phonemes": " ".join(pronunciation.phonemes[index] for index in phones),
            "syllabification_method": syllabification.method.value,
        },
    )


def _consonant_le_finding(
    evidence: WordEvidence,
    pronunciation: Pronunciation,
    alignment: GraphemePhonemeAlignment,
) -> Finding | None:
    """Validate final C-le spelling, pronounced consonants, and silent e."""

    word = evidence.word.original
    folded = word.casefold()
    if len(word) < 3 or not folded.endswith("le"):
        return None
    kinds = pronunciation.phoneme_kinds
    features = pronunciation.phoneme_features
    syllabification = pronunciation.syllabification
    if (
        kinds is None or features is None or syllabification is None
        or len(syllabification.syllables) < 2
    ):
        return None
    final_index = len(syllabification.syllables) - 1
    final_syllable = syllabification.syllables[final_index]
    preceding_consonant_position = len(word) - 3
    l_position = len(word) - 2
    e_position = len(word) - 1

    def links_at(position: int) -> tuple[AlignmentLink, ...]:
        return tuple(
            link for link in alignment.links
            if link.grapheme_span.start <= position < link.grapheme_span.end
        )

    consonant_links = links_at(preceding_consonant_position)
    l_links = links_at(l_position)
    e_links = links_at(e_position)
    if not consonant_links or not l_links or not e_links:
        return None
    if any(link.phoneme_span is None for link in consonant_links + l_links):
        return None
    if any(link.phoneme_span is not None for link in e_links):
        return None
    if not any(
        link.grapheme_span == Span(e_position, e_position + 1)
        and link.phoneme_span is None
        for link in e_links
    ):
        return None

    def consonant_phones(
        links: tuple[AlignmentLink, ...], position: int, *, allow_geminate: bool = False
    ) -> tuple[int, ...]:
        result: set[int] = set()
        for link in links:
            grapheme_span = link.grapheme_span
            mapped_text = word[grapheme_span.start:grapheme_span.end].casefold()
            valid_span = grapheme_span == Span(position, position + 1)
            if allow_geminate:
                valid_span = (
                    grapheme_span.start <= position
                    and grapheme_span.end == position + 1
                    and mapped_text
                    and len(set(mapped_text)) == 1
                )
            if not valid_span:
                return ()
            phones = link.phoneme_span
            if phones is None or phones.start < final_syllable.start or phones.end > final_syllable.end:
                return ()
            result.update(range(phones.start, phones.end))
        indices = tuple(sorted(result))
        if not indices or any(kinds[index] is not PhonemeKind.CONSONANT for index in indices):
            return ()
        return indices

    preceding_phones = consonant_phones(
        consonant_links, preceding_consonant_position, allow_geminate=True
    )
    l_phones = consonant_phones(l_links, l_position)
    if not preceding_phones or not l_phones:
        return None
    if any(PhonemeFeature.LATERAL not in features[index] for index in l_phones):
        return None

    span = Span(preceding_consonant_position, len(word))
    return Finding(
        category=Category.CONSONANT_LE_SYLLABLE,
        granularity=Granularity.SYLLABLE,
        status=AnalysisStatus.SUPPORTED,
        rationale=(
            "The final syllable contains a pronounced consonant followed by "
            "the consonant represented by l, while final e has an explicit "
            "null phoneme alignment."
        ),
        span=span,
        matched_text=word[span.start:span.end],
        syllable_index=final_index,
        pronunciation_variant=pronunciation.variant_id,
        evidence_sources=tuple(sorted({
            pronunciation.source, alignment.source, syllabification.source,
        })),
        details={
            "phonemes": " ".join(
                pronunciation.phonemes[index]
                for index in sorted(set(preceding_phones + l_phones))
            ),
            "syllabification_method": syllabification.method.value,
        },
    )


def detect_syllable_categories(evidence: WordEvidence) -> tuple[Finding, ...]:
    """Return supported closed/open/consonant-le and multisyllabic findings."""

    pronunciations: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() == evidence.word.text:
            pronunciations.setdefault(pronunciation.variant_id, []).append(pronunciation)

    findings: dict[tuple[object, ...], Finding] = {}
    # Syllable count needs pronunciation-backed boundaries but no spelling
    # alignment or broad phoneme-kind annotation.
    pronunciation_counts: dict[str, int] = {}
    for pronunciation in evidence.pronunciations.items:
        pronunciation_counts[pronunciation.variant_id] = (
            pronunciation_counts.get(pronunciation.variant_id, 0) + 1
        )
    for pronunciation in evidence.pronunciations.items:
        syllabification = pronunciation.syllabification
        if (
            pronunciation.word.casefold() != evidence.word.text
            or pronunciation_counts[pronunciation.variant_id] != 1
            or syllabification is None
            or syllabification.method is SyllabificationMethod.HEURISTIC
            or len(syllabification.syllables) < 2
        ):
            continue
        finding = Finding(
            category=Category.MULTISYLLABIC_WORD,
            granularity=Granularity.WORD,
            status=AnalysisStatus.SUPPORTED,
            rationale="This pronunciation is divided into two or more supported syllables.",
            pronunciation_variant=pronunciation.variant_id,
            evidence_sources=(pronunciation.source, syllabification.source),
            details={"syllable_count": str(len(syllabification.syllables)),
                     "syllabification_method": syllabification.method.value},
        )
        findings[(finding.category, finding.pronunciation_variant)] = finding

    for alignment in evidence.alignments.items:
        variants = pronunciations.get(alignment.pronunciation_variant, ())
        if alignment.word.casefold() != evidence.word.text or len(variants) != 1:
            continue
        pronunciation = variants[0]
        syllabification = pronunciation.syllabification
        kinds = pronunciation.phoneme_kinds
        if syllabification is None or kinds is None:
            continue
        if syllabification.method is SyllabificationMethod.HEURISTIC:
            continue

        for syllable_index, syllable in enumerate(syllabification.syllables):
            phone_indices = tuple(range(syllable.start, syllable.end))
            if not phone_indices:
                continue
            span = _phone_span_to_letters(
                pronunciation, alignment, syllable_index, len(evidence.word.original)
            )
            if span is None:
                continue
            first_vowel = any(kinds[index] is PhonemeKind.VOWEL for index in phone_indices)
            final_kind = kinds[phone_indices[-1]]
            if first_vowel and final_kind is PhonemeKind.CONSONANT:
                finding = _finding(
                    evidence, pronunciation, alignment, Category.CLOSED_SYLLABLE,
                    syllable_index, span, phone_indices,
                    "The syllable contains a vowel phoneme and ends in a consonant phoneme.",
                )
                findings[(finding.category, span.start, span.end, finding.pronunciation_variant, syllable_index)] = finding
            elif first_vowel and final_kind is PhonemeKind.VOWEL:
                finding = _finding(
                    evidence, pronunciation, alignment, Category.OPEN_SYLLABLE,
                    syllable_index, span, phone_indices,
                    "The syllable ends in a vowel phoneme and has no following consonant closure.",
                )
                findings[(finding.category, span.start, span.end, finding.pronunciation_variant, syllable_index)] = finding

        consonant_le = _consonant_le_finding(evidence, pronunciation, alignment)
        if consonant_le is not None:
            findings[(consonant_le.category, consonant_le.span, consonant_le.pronunciation_variant)] = consonant_le

    return tuple(sorted(
        findings.values(),
        key=lambda finding: (
            finding.span.start if finding.span else -1,
            finding.span.end if finding.span else -1,
            finding.category.value,
            finding.pronunciation_variant or "",
        ),
    ))
