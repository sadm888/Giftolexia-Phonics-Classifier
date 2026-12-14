"""Stable public interfaces for supplying optional linguistic evidence.

Provider implementations can live in the host application or a separately
chosen resource adapter. This module exposes their protocols and the records
they return without selecting a pronunciation or lexical resource.
"""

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
    SilentERelation,
    SilentEPatternCandidate,
    Syllabification,
    SyllabificationMethod,
)
from ._pipeline import AnalysisProviders
from .memory_providers import (
    InMemoryCompoundProvider,
    InMemoryDiphthongProvider,
    InMemoryIrregularityProvider,
    InMemoryLexicalProvider,
    InMemoryMorphologyProvider,
    InMemoryPronunciationProvider,
    InMemoryRControlledProvider,
    InMemorySilentEProvider,
)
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

__all__ = [
    "AlignmentLink",
    "AlignmentProvider",
    "AnalysisProviders",
    "CompoundCandidate",
    "CompoundComponent",
    "CompoundProvider",
    "DiphthongProvider",
    "GraphemePhonemeAlignment",
    "InflectionCandidate",
    "InMemoryCompoundProvider",
    "InMemoryDiphthongProvider",
    "InMemoryIrregularityProvider",
    "InMemoryLexicalProvider",
    "InMemoryMorphologyProvider",
    "InMemoryPronunciationProvider",
    "InMemoryRControlledProvider",
    "InMemorySilentEProvider",
    "IrregularityProvider",
    "LexicalEntry",
    "LexicalProvider",
    "MorphologyProvider",
    "PhonemeFeature",
    "PhonemeKind",
    "PhonemeSpan",
    "Pronunciation",
    "PronunciationPatternCandidate",
    "PronunciationProvider",
    "ProviderError",
    "RControlledProvider",
    "SilentERelation",
    "SilentEPatternCandidate",
    "SilentEProvider",
    "Syllabification",
    "SyllabificationMethod",
]
