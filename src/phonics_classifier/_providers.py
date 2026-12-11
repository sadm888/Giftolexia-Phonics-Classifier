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
    """Return declared pronunciation variants for a case-folded lookup form."""

    provider_id: str

    def pronunciations(
        self, word: str, *, profile: str | None = None
    ) -> tuple[Pronunciation, ...]:
        """Return declared variants; with no profile, do not silently pick one.

        An empty tuple means this provider has no entry, not that the word is
        irregular. Every returned Pronunciation carries its own profile/source;
        its ``word`` field must be the case-folded lookup form supplied here.
        """


class AlignmentProvider(Protocol):
    """Align the original spelling to one provider-supplied pronunciation."""

    provider_id: str

    def align(
        self, word: str, pronunciation: Pronunciation
    ) -> tuple[GraphemePhonemeAlignment, ...]:
        """Return alignments with grapheme offsets into the exact ``word``.

        ``word`` is the caller's original spelling; ``pronunciation.word`` is
        its case-folded lookup form. The returned alignment's ``word`` must
        preserve the original spelling so all character offsets stay usable.
        """


class LexicalProvider(Protocol):
    """Look up whether a case-folded spelling is a lexical item."""

    provider_id: str

    def lookup(self, word: str) -> LexicalEntry | None:
        """Return an entry or None when no evidence exists.

        ``word`` is case-folded; the returned entry's word should use that form.
        """


class MorphologyProvider(Protocol):
    """Return validated inflections with spans into the original spelling."""

    provider_id: str

    def inflections(self, word: str) -> tuple[InflectionCandidate, ...]:
        """Return candidates with spans into this exact, original-spelling word."""


class CompoundProvider(Protocol):
    """Return attested closed compounds with original-spelling component spans."""

    provider_id: str

    def compounds(self, word: str) -> tuple[CompoundCandidate, ...]:
        """Return validated compounds with component spans into ``word``."""


class SilentEProvider(Protocol):
    """Identify final-e relations with spans into the original spelling."""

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
    """Attest pronunciation-specific vowel-r relations using original offsets."""

    provider_id: str

    def patterns(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
    ) -> tuple[PronunciationPatternCandidate, ...]:
        """Return validated r-controlled occurrences for this variant."""


class DiphthongProvider(Protocol):
    """Identify pronunciation-specific glides with spans into original spelling."""

    provider_id: str

    def patterns(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
    ) -> tuple[PronunciationPatternCandidate, ...]:
        """Return glide-in-one-syllable findings; spelling is only span evidence."""


class IrregularityProvider(Protocol):
    """Compare original-spelling alignment to a declared regular rule set."""

    provider_id: str

    def irregularities(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
        lexical_entry: LexicalEntry,
    ) -> tuple[PronunciationPatternCandidate, ...]:
        """Return localized correspondences outside the named regular inventory."""
