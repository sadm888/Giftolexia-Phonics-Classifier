"""Small in-memory provider adapters for explicitly curated host evidence.

No pronunciation data is bundled. The host supplies records with their own
profile, variant, and source metadata; an unspecified profile returns every
stored variant instead of silently choosing one.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from ._evidence import (
    CompoundCandidate,
    GraphemePhonemeAlignment,
    InflectionCandidate,
    LexicalEntry,
    Pronunciation,
    PronunciationPatternCandidate,
    SilentEPatternCandidate,
)


class _ImmutableInMemoryProvider:
    """Allow adapter fields to be initialized once, then keep them stable."""

    __slots__ = ()

    def __setattr__(self, name: str, value: object) -> None:
        try:
            object.__getattribute__(self, name)
        except AttributeError:
            object.__setattr__(self, name, value)
        else:
            raise AttributeError(f"{type(self).__name__} configuration is immutable")


class InMemoryPronunciationProvider(_ImmutableInMemoryProvider):
    """Serve host-supplied pronunciation records without an external resource."""

    __slots__ = ("provider_id", "_entries")

    def __init__(
        self,
        entries: Mapping[str, tuple[Pronunciation, ...]],
        *,
        provider_id: str = "in-memory-pronunciations",
    ) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be a nonempty string")
        if not isinstance(entries, Mapping):
            raise TypeError("entries must be a mapping of words to pronunciation tuples")

        normalized: dict[str, tuple[Pronunciation, ...]] = {}
        for word, pronunciations in entries.items():
            if not isinstance(word, str) or not word.strip():
                raise ValueError("entry keys must be nonempty words")
            key = word.casefold()
            if key in normalized:
                raise ValueError(f"duplicate case-folded pronunciation entry: {word!r}")
            if not isinstance(pronunciations, tuple) or any(
                not isinstance(item, Pronunciation) for item in pronunciations
            ):
                raise TypeError("each entry value must be a tuple of Pronunciation records")
            if any(item.word != key for item in pronunciations):
                raise ValueError(f"pronunciation word must match entry key {word!r} after case-folding")
            variant_ids = [item.variant_id for item in pronunciations]
            if len(variant_ids) != len(set(variant_ids)):
                raise ValueError(f"duplicate variant ID within an entry: {word!r}")
            normalized[key] = pronunciations

        self.provider_id = provider_id.strip()
        self._entries = MappingProxyType(normalized)

    def pronunciations(
        self, word: str, *, profile: str | None = None
    ) -> tuple[Pronunciation, ...]:
        """Return every stored variant for the word, optionally profile-filtered."""

        if not isinstance(word, str):
            raise TypeError("word must be a string")
        if profile is not None and (not isinstance(profile, str) or not profile.strip()):
            raise ValueError("profile must be a nonempty string or None")
        records = self._entries.get(word.casefold(), ())
        if profile is None:
            return records
        return tuple(item for item in records if item.profile == profile)


class InMemoryLexicalProvider(_ImmutableInMemoryProvider):
    """Serve host-supplied lexical entries without asserting absent words invalid."""

    __slots__ = ("provider_id", "_entries")

    def __init__(
        self,
        entries: Mapping[str, LexicalEntry],
        *,
        provider_id: str = "in-memory-lexicon",
    ) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be a nonempty string")
        if not isinstance(entries, Mapping):
            raise TypeError("entries must be a mapping of words to LexicalEntry records")
        normalized: dict[str, LexicalEntry] = {}
        for word, entry in entries.items():
            if not isinstance(word, str) or not word.strip():
                raise ValueError("entry keys must be nonempty words")
            key = word.casefold()
            if key in normalized:
                raise ValueError(f"duplicate case-folded lexical entry: {word!r}")
            if not isinstance(entry, LexicalEntry):
                raise TypeError("each lexical entry value must be a LexicalEntry")
            if entry.word != key:
                raise ValueError(f"lexical entry word must match key {word!r} after case-folding")
            normalized[key] = entry
        self.provider_id = provider_id.strip()
        self._entries = MappingProxyType(normalized)

    def lookup(self, word: str) -> LexicalEntry | None:
        """Return the matching case-folded entry or ``None`` when absent."""

        if not isinstance(word, str):
            raise TypeError("word must be a string")
        return self._entries.get(word.casefold())


class InMemoryMorphologyProvider(_ImmutableInMemoryProvider):
    """Serve pre-reviewed inflection candidates keyed by exact input spelling."""

    __slots__ = ("provider_id", "_entries")

    def __init__(
        self,
        entries: Mapping[str, tuple[InflectionCandidate, ...]],
        *,
        provider_id: str = "in-memory-morphology",
    ) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be a nonempty string")
        if not isinstance(entries, Mapping):
            raise TypeError("entries must map exact spellings to candidate tuples")
        copied: dict[str, tuple[InflectionCandidate, ...]] = {}
        for word, candidates in entries.items():
            if not isinstance(word, str) or not word:
                raise ValueError("entry keys must be nonempty exact spellings")
            if not isinstance(candidates, tuple) or any(
                not isinstance(item, InflectionCandidate) for item in candidates
            ):
                raise TypeError("each morphology entry must be a tuple of InflectionCandidate records")
            if any(item.word != word for item in candidates):
                raise ValueError("candidate word must exactly match its original-spelling key")
            copied[word] = candidates
        self.provider_id = provider_id.strip()
        self._entries = MappingProxyType(copied)

    def inflections(self, word: str) -> tuple[InflectionCandidate, ...]:
        """Return candidates whose spans were authored for this exact spelling."""

        if not isinstance(word, str):
            raise TypeError("word must be a string")
        return self._entries.get(word, ())


class InMemoryCompoundProvider(_ImmutableInMemoryProvider):
    """Serve attested closed-compound candidates keyed by exact spelling."""

    __slots__ = ("provider_id", "_entries")

    def __init__(
        self,
        entries: Mapping[str, tuple[CompoundCandidate, ...]],
        *,
        provider_id: str = "in-memory-compounds",
    ) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be a nonempty string")
        if not isinstance(entries, Mapping):
            raise TypeError("entries must map exact spellings to candidate tuples")
        copied: dict[str, tuple[CompoundCandidate, ...]] = {}
        for word, candidates in entries.items():
            if not isinstance(word, str) or not word:
                raise ValueError("entry keys must be nonempty exact spellings")
            if not isinstance(candidates, tuple) or any(
                not isinstance(item, CompoundCandidate) for item in candidates
            ):
                raise TypeError("each compound entry must be a tuple of CompoundCandidate records")
            if any(item.word != word for item in candidates):
                raise ValueError("candidate word must exactly match its original-spelling key")
            copied[word] = candidates
        self.provider_id = provider_id.strip()
        self._entries = MappingProxyType(copied)

    def compounds(self, word: str) -> tuple[CompoundCandidate, ...]:
        """Return compound evidence authored against this exact input string."""

        if not isinstance(word, str):
            raise TypeError("word must be a string")
        return self._entries.get(word, ())


def _pattern_entries(
    entries: Mapping[str, tuple[object, ...]],
    *,
    item_type: type[object],
) -> Mapping[str, tuple[object, ...]]:
    if not isinstance(entries, Mapping):
        raise TypeError("entries must map exact spellings to candidate tuples")
    copied: dict[str, tuple[object, ...]] = {}
    for word, candidates in entries.items():
        if not isinstance(word, str) or not word:
            raise ValueError("entry keys must be nonempty exact spellings")
        if not isinstance(candidates, tuple) or any(
            not isinstance(item, item_type) for item in candidates
        ):
            raise TypeError(f"each entry must be a tuple of {item_type.__name__} records")
        if any(getattr(item, "word", None) != word for item in candidates):
            raise ValueError("candidate word must exactly match its original-spelling key")
        copied[word] = candidates
    return MappingProxyType(copied)


class InMemorySilentEProvider(_ImmutableInMemoryProvider):
    """Serve host-attested silent-e relations keyed by exact spelling."""

    __slots__ = ("provider_id", "_entries")

    def __init__(
        self,
        entries: Mapping[str, tuple[SilentEPatternCandidate, ...]],
        *,
        provider_id: str = "in-memory-silent-e",
    ) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be a nonempty string")
        self.provider_id = provider_id.strip()
        self._entries = _pattern_entries(entries, item_type=SilentEPatternCandidate)

    def patterns(
        self,
        word: str,
        pronunciation: Pronunciation,
        alignment: GraphemePhonemeAlignment,
    ) -> tuple[SilentEPatternCandidate, ...]:
        if not isinstance(word, str):
            raise TypeError("word must be a string")
        return tuple(
            item for item in self._entries.get(word, ())
            if item.pronunciation_variant == pronunciation.variant_id
        )


class _InMemoryPronunciationPatternProvider(_ImmutableInMemoryProvider):
    """Shared exact-spelling store for provider-attested variant patterns."""

    __slots__ = ("provider_id", "_entries")

    def __init__(
        self,
        entries: Mapping[str, tuple[PronunciationPatternCandidate, ...]],
        *,
        provider_id: str,
    ) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be a nonempty string")
        self.provider_id = provider_id.strip()
        self._entries = _pattern_entries(entries, item_type=PronunciationPatternCandidate)

    def _for_variant(self, word: str, pronunciation: Pronunciation):
        if not isinstance(word, str):
            raise TypeError("word must be a string")
        return tuple(
            item for item in self._entries.get(word, ())
            if item.pronunciation_variant == pronunciation.variant_id
        )


class InMemoryRControlledProvider(_InMemoryPronunciationPatternProvider):
    """Serve host-attested r-controlled pattern records."""

    __slots__ = ()

    def __init__(
        self,
        entries: Mapping[str, tuple[PronunciationPatternCandidate, ...]],
        *,
        provider_id: str = "in-memory-r-controlled",
    ) -> None:
        super().__init__(entries, provider_id=provider_id)

    def patterns(self, word: str, pronunciation: Pronunciation,
                 alignment: GraphemePhonemeAlignment) -> tuple[PronunciationPatternCandidate, ...]:
        return self._for_variant(word, pronunciation)


class InMemoryDiphthongProvider(_InMemoryPronunciationPatternProvider):
    """Serve host-attested diphthong pattern records."""

    __slots__ = ()

    def __init__(
        self,
        entries: Mapping[str, tuple[PronunciationPatternCandidate, ...]],
        *,
        provider_id: str = "in-memory-diphthongs",
    ) -> None:
        super().__init__(entries, provider_id=provider_id)

    def patterns(self, word: str, pronunciation: Pronunciation,
                 alignment: GraphemePhonemeAlignment) -> tuple[PronunciationPatternCandidate, ...]:
        return self._for_variant(word, pronunciation)


class InMemoryIrregularityProvider(_InMemoryPronunciationPatternProvider):
    """Serve host-attested exception records when lexical evidence is present."""

    __slots__ = ()

    def __init__(
        self,
        entries: Mapping[str, tuple[PronunciationPatternCandidate, ...]],
        *,
        provider_id: str = "in-memory-irregularities",
    ) -> None:
        super().__init__(entries, provider_id=provider_id)

    def irregularities(self, word: str, pronunciation: Pronunciation,
                       alignment: GraphemePhonemeAlignment,
                       lexical_entry: LexicalEntry | None) -> tuple[PronunciationPatternCandidate, ...]:
        if not isinstance(word, str):
            raise TypeError("word must be a string")
        if lexical_entry is None or lexical_entry.word.casefold() != word.casefold():
            return ()
        return self._for_variant(word, pronunciation)


__all__ = [
    "InMemoryCompoundProvider",
    "InMemoryDiphthongProvider",
    "InMemoryIrregularityProvider",
    "InMemoryLexicalProvider",
    "InMemoryMorphologyProvider",
    "InMemoryPronunciationProvider",
    "InMemoryRControlledProvider",
    "InMemorySilentEProvider",
]
