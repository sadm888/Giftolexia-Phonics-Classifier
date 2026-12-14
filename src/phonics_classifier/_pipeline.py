"""Shared evidence collection for one expected word.

This module gathers evidence only. It does not decide whether any of the 16
phonics categories applies; those decisions belong to category detectors.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Generic, TypeVar

from ._evidence import (
    AlignmentLink,
    CompoundCandidate,
    CompoundComponent,
    GraphemePhonemeAlignment,
    InflectionCandidate,
    LexicalEntry,
    PhonemeFeature,
    PhonemeKind,
    PhonemeSpan,
    Pronunciation,
    PronunciationPatternCandidate,
    SilentEPatternCandidate,
    Syllabification,
    SyllabificationMethod,
)
from ._input import NormalizedWord, normalize_word
from ._patterns import PatternCandidate, scan_patterns
from ._providers import (
    AlignmentProvider,
    CompoundProvider,
    DiphthongProvider,
    IrregularityProvider,
    LexicalProvider,
    MorphologyProvider,
    PronunciationProvider,
    ProviderError,
    RControlledProvider,
    SilentEProvider,
)
from .models import Span

T = TypeVar("T")


def _items_are_valid(
    values: tuple[object, ...],
    expected_type: type[object] | None,
    valid_item: Callable[[object], bool] | None,
) -> bool:
    try:
        return all(
            (expected_type is None or isinstance(value, expected_type))
            and (valid_item is None or valid_item(value))
            for value in values
        )
    except (AttributeError, TypeError, ValueError):
        return False


class EvidenceState(str, Enum):
    RETURNED = "returned"
    NO_ENTRY = "no_entry"
    UNCONFIGURED = "unconfigured"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ProviderResult(Generic[T]):
    """Outcome for one provider call, kept separate from category status."""

    provider_id: str | None
    state: EvidenceState
    items: tuple[T, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class AnalysisProviders:
    """Optional resources supplied by the host or a later package setup."""

    pronunciation: PronunciationProvider | None = None
    alignment: AlignmentProvider | None = None
    lexical: LexicalProvider | None = None
    morphology: MorphologyProvider | None = None
    compounds: CompoundProvider | None = None
    silent_e: SilentEProvider | None = None
    r_controlled: RControlledProvider | None = None
    diphthongs: DiphthongProvider | None = None
    irregularity: IrregularityProvider | None = None

    def __post_init__(self) -> None:
        """Fail early when a configured adapter lacks its required operation."""

        required_methods = (
            ("pronunciation", "pronunciations"),
            ("alignment", "align"),
            ("lexical", "lookup"),
            ("morphology", "inflections"),
            ("compounds", "compounds"),
            ("silent_e", "patterns"),
            ("r_controlled", "patterns"),
            ("diphthongs", "patterns"),
            ("irregularity", "irregularities"),
        )
        for field_name, method_name in required_methods:
            provider = getattr(self, field_name)
            if provider is not None and not callable(getattr(provider, method_name, None)):
                raise TypeError(
                    f"{field_name} provider must expose callable {method_name}()"
                )


@dataclass(frozen=True, slots=True)
class WordEvidence:
    """All shared evidence collected for one normalized expected word."""

    word: NormalizedWord
    patterns: tuple[PatternCandidate, ...]
    pronunciations: ProviderResult[Pronunciation]
    alignments: ProviderResult[GraphemePhonemeAlignment]
    lexical_entry: ProviderResult[LexicalEntry]
    inflections: ProviderResult[InflectionCandidate]
    compounds: ProviderResult[CompoundCandidate]
    silent_e_patterns: ProviderResult[SilentEPatternCandidate]
    r_controlled_patterns: ProviderResult[PronunciationPatternCandidate]
    diphthong_patterns: ProviderResult[PronunciationPatternCandidate]
    irregularities: ProviderResult[PronunciationPatternCandidate]


def _many(
    provider: object | None,
    method_name: str,
    *args: object,
    expected_type: type[object] | None = None,
    valid_item: Callable[[object], bool] | None = None,
    **kwargs: object,
):
    if provider is None:
        return ProviderResult(None, EvidenceState.UNCONFIGURED)
    provider_id = getattr(provider, "provider_id", type(provider).__name__)
    try:
        values = tuple(getattr(provider, method_name)(*args, **kwargs))
    except ProviderError as error:
        return ProviderResult(str(provider_id), EvidenceState.FAILED, error=str(error))
    if not _items_are_valid(values, expected_type, valid_item):
        return ProviderResult(
            str(provider_id), EvidenceState.FAILED,
            error=f"{method_name} returned invalid evidence",
        )
    state = EvidenceState.RETURNED if values else EvidenceState.NO_ENTRY
    return ProviderResult(str(provider_id), state, items=values)


def _one(
    provider: object | None,
    method_name: str,
    *args: object,
    expected_type: type[object] | None = None,
    valid_item: Callable[[object], bool] | None = None,
    **kwargs: object,
):
    if provider is None:
        return ProviderResult(None, EvidenceState.UNCONFIGURED)
    provider_id = getattr(provider, "provider_id", type(provider).__name__)
    try:
        value = getattr(provider, method_name)(*args, **kwargs)
    except ProviderError as error:
        return ProviderResult(str(provider_id), EvidenceState.FAILED, error=str(error))
    if value is None:
        return ProviderResult(str(provider_id), EvidenceState.NO_ENTRY)
    if not _items_are_valid((value,), expected_type, valid_item):
        return ProviderResult(
            str(provider_id), EvidenceState.FAILED,
            error=f"{method_name} returned invalid evidence",
        )
    return ProviderResult(str(provider_id), EvidenceState.RETURNED, items=(value,))


def _span_fits(span: object, length: int) -> bool:
    return (
        isinstance(span, Span)
        and span.start < span.end
        and span.end <= length
    )


def _phoneme_span_fits(span: object, length: int) -> bool:
    return (
        isinstance(span, PhonemeSpan)
        and span.start < span.end
        and span.end <= length
    )


def _alignment_fits(
    alignment: object,
    original_word: str,
    pronunciation: Pronunciation,
) -> bool:
    if not isinstance(alignment, GraphemePhonemeAlignment):
        return False
    if (
        alignment.word != original_word
        or alignment.pronunciation_variant != pronunciation.variant_id
        or not isinstance(alignment.source, str)
        or not alignment.source
        or not isinstance(alignment.links, tuple)
    ):
        return False
    for link in alignment.links:
        if not isinstance(link, AlignmentLink) or not _span_fits(
            link.grapheme_span, len(original_word)
        ):
            return False
        if (
            not isinstance(link.source, str)
            or not link.source
            or not isinstance(link.rationale, str)
            or not link.rationale
        ):
            return False
        phone_span = link.phoneme_span
        if phone_span is not None and not _phoneme_span_fits(
            phone_span, len(pronunciation.phonemes)
        ):
            return False
    return True


def _pronunciation_fits(pronunciation: object, lookup_form: str) -> bool:
    if not isinstance(pronunciation, Pronunciation):
        return False
    if (
        pronunciation.word != lookup_form
        or not isinstance(pronunciation.phonemes, tuple)
        or not pronunciation.phonemes
        or any(not isinstance(phone, str) or not phone for phone in pronunciation.phonemes)
        or any(not isinstance(value, str) or not value for value in (
            pronunciation.profile, pronunciation.variant_id, pronunciation.source,
        ))
    ):
        return False
    if pronunciation.syllabification is not None:
        syllabification = pronunciation.syllabification
        if (
            not isinstance(syllabification, Syllabification)
            or not isinstance(syllabification.method, SyllabificationMethod)
            or not isinstance(syllabification.source, str)
            or not syllabification.source
            or not isinstance(syllabification.syllables, tuple)
            or not syllabification.syllables
            or any(
                not isinstance(syllable, PhonemeSpan)
                or not _phoneme_span_fits(syllable, len(pronunciation.phonemes))
                for syllable in syllabification.syllables
            )
        ):
            return False
    if pronunciation.phoneme_kinds is not None and (
        not isinstance(pronunciation.phoneme_kinds, tuple)
        or len(pronunciation.phoneme_kinds) != len(pronunciation.phonemes)
        or any(not isinstance(kind, PhonemeKind) for kind in pronunciation.phoneme_kinds)
    ):
        return False
    if pronunciation.phoneme_features is not None and (
        not isinstance(pronunciation.phoneme_features, tuple)
        or len(pronunciation.phoneme_features) != len(pronunciation.phonemes)
        or any(
            not isinstance(features, frozenset)
            or any(not isinstance(feature, PhonemeFeature) for feature in features)
            for features in pronunciation.phoneme_features
        )
    ):
        return False
    return True


def _inflection_fits(candidate: object, word: NormalizedWord) -> bool:
    return (
        isinstance(candidate, InflectionCandidate)
        and all(isinstance(value, str) and value for value in (
            candidate.word, candidate.base, candidate.suffix, candidate.inflection,
            candidate.source, candidate.rationale,
        ))
        and candidate.word.casefold() == word.text
        and _span_fits(candidate.base_span, len(word.original))
        and _span_fits(candidate.suffix_span, len(word.original))
    )


def _compound_fits(candidate: object, word: NormalizedWord) -> bool:
    return (
        isinstance(candidate, CompoundCandidate)
        and isinstance(candidate.source, str)
        and bool(candidate.source)
        and isinstance(candidate.rationale, str)
        and bool(candidate.rationale)
        and isinstance(candidate.word, str)
        and bool(candidate.word)
        and candidate.word.casefold() == word.text
        and isinstance(candidate.components, tuple)
        and all(
            isinstance(component, CompoundComponent)
            and isinstance(component.word, str)
            and bool(component.word)
            and _span_fits(component.span, len(word.original))
            for component in candidate.components
        )
    )


def _silent_e_fits(
    candidate: object,
    word: NormalizedWord,
    pronunciation: Pronunciation,
) -> bool:
    return (
        isinstance(candidate, SilentEPatternCandidate)
        and all(isinstance(value, str) and value for value in (
            candidate.word, candidate.pronunciation_variant,
            candidate.source, candidate.rationale,
        ))
        and candidate.word.casefold() == word.text
        and candidate.pronunciation_variant == pronunciation.variant_id
        and _span_fits(candidate.vowel_span, len(word.original))
        and _span_fits(candidate.consonant_span, len(word.original))
        and _span_fits(candidate.silent_e_span, len(word.original))
    )


def _alignment_patterns(
    provider: object | None,
    method_name: str,
    word: str,
    pronunciations: ProviderResult[Pronunciation],
    alignments: ProviderResult[GraphemePhonemeAlignment],
    *,
    lexical_entry: ProviderResult[LexicalEntry] | None = None,
) -> ProviderResult[PronunciationPatternCandidate]:
    """Call a candidate provider with the original spelling per evidence path."""

    if provider is None:
        return ProviderResult(None, EvidenceState.UNCONFIGURED)
    provider_id = str(getattr(provider, "provider_id", type(provider).__name__))
    lookup_form = word.casefold()
    if not alignments.items:
        return ProviderResult(provider_id, EvidenceState.NO_ENTRY)
    lexical = (
        lexical_entry.items[0]
        if lexical_entry is not None
        and lexical_entry.state is EvidenceState.RETURNED
        and len(lexical_entry.items) == 1
        and lexical_entry.items[0].word.casefold() == lookup_form
        else None
    )
    if method_name == "irregularities" and lexical is None:
        return ProviderResult(provider_id, EvidenceState.NO_ENTRY)

    by_variant: dict[str, list[Pronunciation]] = {}
    for pronunciation in pronunciations.items:
        if pronunciation.word.casefold() == lookup_form:
            by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)
    candidates: list[PronunciationPatternCandidate] = []
    failure: str | None = None
    for alignment in alignments.items:
        matches = by_variant.get(alignment.pronunciation_variant, ())
        if alignment.word.casefold() != lookup_form or len(matches) != 1:
            continue
        args: tuple[object, ...] = (word, matches[0], alignment)
        if method_name == "irregularities":
            args += (lexical,)
        result = _many(
            provider,
            method_name,
            *args,
            expected_type=PronunciationPatternCandidate,
            valid_item=lambda candidate: (
                isinstance(candidate.word, str)
                and isinstance(candidate.pronunciation_variant, str)
                and isinstance(candidate.source, str)
                and bool(candidate.source)
                and isinstance(candidate.rationale, str)
                and bool(candidate.rationale)
                and candidate.word.casefold() == lookup_form
                and candidate.pronunciation_variant == matches[0].variant_id
                and _span_fits(candidate.grapheme_span, len(word))
                and _phoneme_span_fits(
                    candidate.phoneme_span, len(matches[0].phonemes)
                )
            ),
        )
        candidates.extend(result.items)
        if result.state is EvidenceState.FAILED:
            failure = result.error
    if failure is not None:
        return ProviderResult(
            provider_id, EvidenceState.FAILED, items=tuple(candidates), error=failure
        )
    state = EvidenceState.RETURNED if candidates else EvidenceState.NO_ENTRY
    return ProviderResult(provider_id, state, items=tuple(candidates))


def collect_word_evidence(
    word: str,
    providers: AnalysisProviders = AnalysisProviders(),
    *,
    profile: str | None = None,
) -> WordEvidence:
    """Normalize and gather spelling, pronunciation, and lexical evidence.

    Documented ``ProviderError`` failures and malformed returned evidence are
    recorded as failed outcomes; unexpected provider/programming exceptions
    remain visible to the caller. Alignment is attempted separately for every
    pronunciation returned by the pronunciation source.
    Lookup-only providers receive the case-folded form. Providers returning
    character spans receive the untouched original spelling so their offsets
    match the public result coordinate system.
    If no pronunciation is available, the alignment provider is marked
    unconfigured or no-entry consistently with its availability.
    """

    normalized = normalize_word(word)
    pronunciations = _many(
        providers.pronunciation,
        "pronunciations",
        normalized.text,
        expected_type=Pronunciation,
        valid_item=lambda pronunciation: _pronunciation_fits(
            pronunciation, normalized.text
        ),
        profile=profile,
    )

    if providers.alignment is None:
        alignments = ProviderResult(None, EvidenceState.UNCONFIGURED)
    elif not pronunciations.items:
        provider_id = str(getattr(
            providers.alignment, "provider_id", type(providers.alignment).__name__
        ))
        alignments = ProviderResult(provider_id, EvidenceState.NO_ENTRY)
    else:
        alignment_items: list[GraphemePhonemeAlignment] = []
        failure: str | None = None
        for pronunciation in pronunciations.items:
            result = _many(
                providers.alignment,
                "align",
                normalized.original,
                pronunciation,
                expected_type=GraphemePhonemeAlignment,
                valid_item=lambda alignment: _alignment_fits(
                    alignment, normalized.original, pronunciation
                ),
            )
            alignment_items.extend(result.items)
            if result.state is EvidenceState.FAILED:
                failure = result.error
        provider_id = str(getattr(
            providers.alignment, "provider_id", type(providers.alignment).__name__
        ))
        if failure is not None:
            alignments = ProviderResult(
                provider_id,
                EvidenceState.FAILED,
                items=tuple(alignment_items),
                error=failure,
            )
        else:
            state = EvidenceState.RETURNED if alignment_items else EvidenceState.NO_ENTRY
            alignments = ProviderResult(provider_id, state, items=tuple(alignment_items))

    lexical = _one(
        providers.lexical,
        "lookup",
        normalized.text,
        expected_type=LexicalEntry,
        valid_item=lambda entry: (
            isinstance(entry.word, str)
            and entry.word.casefold() == normalized.text
            and isinstance(entry.source, str)
            and bool(entry.source)
            and isinstance(entry.parts_of_speech, tuple)
            and all(isinstance(value, str) for value in entry.parts_of_speech)
        ),
    )
    # These providers return spans, so they receive the untouched input and
    # can report coordinates directly in the caller's original spelling.
    inflections = _many(
        providers.morphology,
        "inflections",
        normalized.original,
        expected_type=InflectionCandidate,
        valid_item=lambda candidate: _inflection_fits(candidate, normalized),
    )
    compounds = _many(
        providers.compounds,
        "compounds",
        normalized.original,
        expected_type=CompoundCandidate,
        valid_item=lambda candidate: _compound_fits(candidate, normalized),
    )

    if providers.silent_e is None:
        silent_e_patterns = ProviderResult(None, EvidenceState.UNCONFIGURED)
    elif not alignments.items:
        silent_e_patterns = ProviderResult(
            str(getattr(providers.silent_e, "provider_id", type(providers.silent_e).__name__)),
            EvidenceState.NO_ENTRY,
        )
    else:
        pronunciation_by_variant: dict[str, list[Pronunciation]] = {}
        for pronunciation in pronunciations.items:
            if pronunciation.word.casefold() == normalized.text:
                pronunciation_by_variant.setdefault(pronunciation.variant_id, []).append(pronunciation)
        candidates: list[SilentEPatternCandidate] = []
        failure: str | None = None
        for alignment in alignments.items:
            matching = pronunciation_by_variant.get(alignment.pronunciation_variant, ())
            if len(matching) != 1 or alignment.word.casefold() != normalized.text:
                continue
            result = _many(
                providers.silent_e,
                "patterns",
                normalized.original,
                matching[0],
                alignment,
                expected_type=SilentEPatternCandidate,
                valid_item=lambda candidate: _silent_e_fits(
                    candidate, normalized, matching[0]
                ),
            )
            candidates.extend(result.items)
            if result.state is EvidenceState.FAILED:
                failure = result.error
        provider_id = str(
            getattr(providers.silent_e, "provider_id", type(providers.silent_e).__name__)
        )
        if failure is not None:
            silent_e_patterns = ProviderResult(
                provider_id,
                EvidenceState.FAILED,
                items=tuple(candidates),
                error=failure,
            )
        else:
            state = EvidenceState.RETURNED if candidates else EvidenceState.NO_ENTRY
            silent_e_patterns = ProviderResult(provider_id, state, items=tuple(candidates))

    r_controlled_patterns = _alignment_patterns(
        providers.r_controlled, "patterns", normalized.original, pronunciations, alignments
    )
    diphthong_patterns = _alignment_patterns(
        providers.diphthongs, "patterns", normalized.original, pronunciations, alignments
    )
    irregularities = _alignment_patterns(
        providers.irregularity,
        "irregularities",
        normalized.original,
        pronunciations,
        alignments,
        lexical_entry=lexical,
    )

    return WordEvidence(
        word=normalized,
        patterns=scan_patterns(normalized),
        pronunciations=pronunciations,
        alignments=alignments,
        lexical_entry=lexical,
        inflections=inflections,
        compounds=compounds,
        silent_e_patterns=silent_e_patterns,
        r_controlled_patterns=r_controlled_patterns,
        diphthong_patterns=diphthong_patterns,
        irregularities=irregularities,
    )
