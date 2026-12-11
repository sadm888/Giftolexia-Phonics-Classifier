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
class EvidenceProviders:
    """Optional resources supplied by the host or a later package setup."""

    pronunciation: PronunciationProvider | None = None
    alignment: AlignmentProvider | None = None
    lexical: LexicalProvider | None = None
    morphology: MorphologyProvider | None = None
    compounds: CompoundProvider | None = None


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


def collect_word_evidence(
    word: str,
    providers: EvidenceProviders = EvidenceProviders(),
    *,
    profile: str | None = None,
) -> WordEvidence:
    """Normalize and gather spelling, pronunciation, and lexical evidence.

    Only the documented ``ProviderError`` is converted to a failed outcome;
    programming errors remain visible to the caller. Alignment is attempted
    separately for every pronunciation returned by the pronunciation source.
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
                normalized.text,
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
    inflections = _many(providers.morphology, "inflections", normalized.text)
    compounds = _many(providers.compounds, "compounds", normalized.text)

    return WordEvidence(
        word=normalized,
        patterns=scan_patterns(normalized),
        pronunciations=pronunciations,
        alignments=alignments,
        lexical_entry=lexical,
        inflections=inflections,
        compounds=compounds,
    )
