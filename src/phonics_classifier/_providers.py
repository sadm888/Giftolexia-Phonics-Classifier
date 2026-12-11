"""Provider protocols for replaceable pronunciation and lexical resources."""

from __future__ import annotations

from typing import Protocol

from ._evidence import (
    CompoundCandidate,
    GraphemePhonemeAlignment,
    InflectionCandidate,
    LexicalEntry,
    Pronunciation,
    PronunciationPatternCandidate,
    SilentEPatternCandidate,
)


class ProviderError(RuntimeError):
    """A configured provider failed; this is not a negative classification."""


class PronunciationProvider(Protocol):
    """Return declared pronunciation variants for one normalized word."""

    provider_id: str

    def pronunciations(
        self, word: str, *, profile: str | None = None
    ) -> tuple[Pronunciation, ...]:
        """Return declared variants; with no profile, do not silently pick one.

        An empty tuple means this provider has no entry, not that the word is
        irregular. Every returned Pronunciation carries its own profile/source.
        """


class AlignmentProvider(Protocol):
    """Align a spelling to one provider-supplied pronunciation variant."""

    provider_id: str

    def align(
        self, word: str, pronunciation: Pronunciation
    ) -> tuple[GraphemePhonemeAlignment, ...]:
        """Return one or more candidate alignments with source provenance."""


class LexicalProvider(Protocol):
    """Look up whether a normalized spelling is an established lexical item."""

    provider_id: str

    def lookup(self, word: str) -> LexicalEntry | None:
        """Return an entry or None when the provider has no lexical evidence."""


class MorphologyProvider(Protocol):
    """Return validated inflection candidates rather than suffix substrings."""

    provider_id: str

    def inflections(self, word: str) -> tuple[InflectionCandidate, ...]:
        """Return candidates with valid bases, grammatical function, and spans."""


class CompoundProvider(Protocol):
    """Return attested closed compounds; component words alone do not suffice."""

    provider_id: str

    def compounds(self, word: str) -> tuple[CompoundCandidate, ...]:
        """Return validated compound analyses with component spans."""


class SilentEProvider(Protocol):
    """Identify validated final-e orthographic relations for one alignment."""

    provider_id: str

    def patterns(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
    ) -> tuple[SilentEPatternCandidate, ...]:
        """Return VCe relations with original spans and an explicit subtype.

        The provider must distinguish a long-vowel pattern, soft-consonant
        effect, or non-long-vowel exception; a silent final e alone is not
        sufficient evidence for a VCe pattern.
        """


class RControlledProvider(Protocol):
    """Attest pronunciation-specific vowel-r relations within a syllable."""

    provider_id: str

    def patterns(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
    ) -> tuple[PronunciationPatternCandidate, ...]:
        """Return validated r-controlled occurrences for this variant."""


class DiphthongProvider(Protocol):
    """Apply a documented phonological convention to identify glides."""

    provider_id: str

    def patterns(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
    ) -> tuple[PronunciationPatternCandidate, ...]:
        """Return glide-in-one-syllable findings; spelling is only span evidence."""


class IrregularityProvider(Protocol):
    """Compare a lexical word's alignment with a declared regular rule set."""

    provider_id: str

    def irregularities(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
        lexical_entry: LexicalEntry,
    ) -> tuple[PronunciationPatternCandidate, ...]:
        """Return localized correspondences outside the named regular inventory."""
