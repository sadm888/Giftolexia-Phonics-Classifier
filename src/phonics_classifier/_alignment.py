"""Rule-driven grapheme/phoneme alignment with explicit ambiguity handling.

This module supplies an algorithm, not a default English mapping inventory.
Callers must provide rules whose phoneme labels match the pronunciation
provider's phoneset. No pronunciation or spelling correspondence is guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, Iterable

from ._evidence import (
    AlignmentLink,
    GraphemePhonemeAlignment,
    PhonemeSpan,
    Pronunciation,
)
from ._input import NormalizedWord
from .models import Span


@dataclass(frozen=True, slots=True)
class AlignmentRule:
    """One explicit spelling-chunk to phoneme-chunk correspondence.

    An empty `phonemes` tuple represents a silent spelling chunk. Rules must
    consume at least one grapheme, so the search graph is acyclic.
    """

    rule_id: str
    grapheme: str
    phonemes: tuple[str, ...]
    source: str
    rationale: str
    condition: Callable[[NormalizedWord, int, Pronunciation, int], bool] | None = None

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) for value in (
            self.rule_id, self.grapheme, self.source, self.rationale,
        )):
            raise TypeError("Alignment rule id, grapheme, source, and rationale must be strings")
        if not self.rule_id.strip() or not self.grapheme or not self.source.strip():
            raise ValueError("Alignment rule id, grapheme, and source are required")
        if self.grapheme != self.grapheme.casefold():
            raise ValueError("Alignment rule graphemes must be case-folded")
        if not isinstance(self.phonemes, tuple) or any(
            not isinstance(phone, str) for phone in self.phonemes
        ):
            raise TypeError("Alignment rule phonemes must be a tuple of strings")
        if any(not phone for phone in self.phonemes):
            raise ValueError("Alignment rule phoneme labels must not be empty")
        if not self.rationale.strip():
            raise ValueError("Alignment rule rationale must not be empty")
        if self.condition is not None and not callable(self.condition):
            raise TypeError("Alignment rule condition must be callable or None")


@dataclass(frozen=True, slots=True)
class AlignmentSearchResult:
    """All returned complete alignments and whether the result was capped."""

    alignments: tuple[GraphemePhonemeAlignment, ...]
    truncated: bool

    def __post_init__(self) -> None:
        if not isinstance(self.alignments, tuple) or any(
            not isinstance(alignment, GraphemePhonemeAlignment)
            for alignment in self.alignments
        ):
            raise TypeError("alignments must be a tuple of GraphemePhonemeAlignment records")
        if not isinstance(self.truncated, bool):
            raise TypeError("truncated must be a boolean")


def align_with_rules(
    word: NormalizedWord,
    pronunciation: Pronunciation,
    rules: Iterable[AlignmentRule],
    *,
    max_alignments: int = 256,
) -> AlignmentSearchResult:
    """Find complete rule-compatible alignments for one pronunciation.

    Returns no alignment if the supplied rules cannot account for every
    normalized spelling character and every pronunciation phoneme. Multiple
    complete paths are retained; reaching `max_alignments` is reported through
    `truncated=True`, never hidden. Each returned alignment is tied to the
    pronunciation variant passed by the caller.
    """

    if not isinstance(word, NormalizedWord):
        raise TypeError("word must be a NormalizedWord")
    if not isinstance(pronunciation, Pronunciation):
        raise TypeError("pronunciation must be a Pronunciation")
    if not isinstance(max_alignments, int) or isinstance(max_alignments, bool):
        raise TypeError("max_alignments must be an integer")
    if max_alignments < 1:
        raise ValueError("max_alignments must be at least 1")
    if pronunciation.word.casefold() != word.text:
        raise ValueError("Pronunciation word does not match normalized spelling")

    rule_items = tuple(rules)
    if any(not isinstance(rule, AlignmentRule) for rule in rule_items):
        raise TypeError("rules must contain only AlignmentRule records")
    rule_list = tuple(sorted(
        rule_items, key=lambda rule: (rule.grapheme, rule.phonemes, rule.rule_id)
    ))
    if not rule_list:
        return AlignmentSearchResult((), False)

    # Keep one extra complete path so truncation is reported only when at
    # least one additional alignment really exists.
    path_limit = max_alignments + 1

    @lru_cache(maxsize=None)
    def suffixes(letter_index: int, phone_index: int) -> tuple[tuple[tuple[AlignmentRule, int, int, int, int], ...], bool]:
        if letter_index == len(word.text) and phone_index == len(pronunciation.phonemes):
            return (((),), False)
        if letter_index >= len(word.text):
            return ((), False)

        paths: list[tuple[tuple[AlignmentRule, int, int, int, int], ...]] = []
        truncated = False
        for rule in rule_list:
            letter_end = letter_index + len(rule.grapheme)
            if word.text[letter_index:letter_end] != rule.grapheme:
                continue
            if rule.condition is not None and not rule.condition(
                word, letter_index, pronunciation, phone_index
            ):
                continue
            phone_end = phone_index + len(rule.phonemes)
            if pronunciation.phonemes[phone_index:phone_end] != rule.phonemes:
                continue

            tails, tail_truncated = suffixes(letter_end, phone_end)
            truncated = truncated or tail_truncated
            for tail in tails:
                paths.append(((rule, letter_index, letter_end, phone_index, phone_end),) + tail)
                if len(paths) == path_limit:
                    return (tuple(paths[:max_alignments]), True)
        return (tuple(paths), truncated)

    paths, truncated = suffixes(0, 0)
    alignments: list[GraphemePhonemeAlignment] = []
    for path_index, path in enumerate(paths):
        links = tuple(
            AlignmentLink(
                grapheme_span=word.original_span(Span(letter_start, letter_end)),
                phoneme_span=(
                    PhonemeSpan(phone_start, phone_end)
                    if phone_start != phone_end
                    else None
                ),
                rationale=rule.rationale,
                source=rule.source,
            )
            for rule, letter_start, letter_end, phone_start, phone_end in path
        )
        alignments.append(
            GraphemePhonemeAlignment(
                word=word.original,
                pronunciation_variant=pronunciation.variant_id,
                links=links,
                source=f"rule-alignment:{path_index + 1}",
            )
        )

    return AlignmentSearchResult(tuple(alignments), truncated)
