"""Shared evidence collection for one expected word.

This module gathers evidence only. It does not decide whether any of the 16
phonics categories applies; those decisions belong to category detectors.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar

from ._evidence import (
    CompoundCandidate,
    GraphemePhonemeAlignment,
    InflectionCandidate,
    LexicalEntry,
    Pronunciation,
    PronunciationPatternCandidate,
    SilentEPatternCandidate,
)
from ._input import NormalizedWord, normalize_word
from ._patterns import PatternCandidate, scan_patterns
from ._providers import (
    AlignmentProvider,
    CompoundProvider,
    LexicalProvider,
    MorphologyProvider,
    PronunciationProvider,
    ProviderError,
    RControlledProvider,
    DiphthongProvider,
    IrregularityProvider,
    SilentEProvider,
)

T = TypeVar("T")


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


def _many(provider: object | None, method_name: str, *args: object, **kwargs: object):
    if provider is None:
        return ProviderResult(None, EvidenceState.UNCONFIGURED)
    provider_id = getattr(provider, "provider_id", type(provider).__name__)
    try:
        values = tuple(getattr(provider, method_name)(*args, **kwargs))
    except ProviderError as error:
        return ProviderResult(str(provider_id), EvidenceState.FAILED, error=str(error))
    state = EvidenceState.RETURNED if values else EvidenceState.NO_ENTRY
    return ProviderResult(str(provider_id), state, items=values)


def _one(provider: object | None, method_name: str, *args: object, **kwargs: object):
    if provider is None:
        return ProviderResult(None, EvidenceState.UNCONFIGURED)
    provider_id = getattr(provider, "provider_id", type(provider).__name__)
    try:
        value = getattr(provider, method_name)(*args, **kwargs)
    except ProviderError as error:
        return ProviderResult(str(provider_id), EvidenceState.FAILED, error=str(error))
    if value is None:
        return ProviderResult(str(provider_id), EvidenceState.NO_ENTRY)
    return ProviderResult(str(provider_id), EvidenceState.RETURNED, items=(value,))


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
        result = _many(provider, method_name, *args)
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

    Only the documented ``ProviderError`` is converted to a failed outcome;
    programming errors remain visible to the caller. Alignment is attempted
    separately for every pronunciation returned by the pronunciation source.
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

    lexical = _one(providers.lexical, "lookup", normalized.text)
    # These providers return spans, so they receive the untouched input and
    # can report coordinates directly in the caller's original spelling.
    inflections = _many(providers.morphology, "inflections", normalized.original)
    compounds = _many(providers.compounds, "compounds", normalized.original)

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
