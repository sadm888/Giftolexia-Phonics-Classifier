"""Provider protocols for replaceable pronunciation and lexical resources."""

from __future__ import annotations

from typing import Protocol

from ._evidence import (
    CompoundCandidate,
    GraphemePhonemeAlignment,
    InflectionCandidate,
    LexicalEntry,
    Pronunciation,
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
