"""Direct pattern candidate scanning; candidates are not classifications."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from ._input import NormalizedWord
from .models import Span


class PatternFamily(str, Enum):
    CONSONANT_DIGRAPH = "consonant_digraph"
    CONSONANT_SPECIAL = "consonant_special_spelling"
    CONSONANT_TRIGRAPH = "consonant_trigraph"
    CONSONANT_BLEND = "consonant_blend"
    VOWEL_GRAPHEME = "vowel_grapheme"


@dataclass(frozen=True, slots=True)
class PatternRule:
    rule_id: str
    spelling: str
    family: PatternFamily
    note: str


@dataclass(frozen=True, slots=True)
class PatternCandidate:
    """A matching spelling span awaiting contextual/phonological validation."""

    rule_id: str
    spelling: str
    family: PatternFamily
    normalized_span: Span
    original_span: Span
    note: str


CONSONANT_DIGRAPHS = (
    "sh", "ch", "th", "ph", "wh", "ng", "ck", "kn", "wr",
)
CONSONANT_SPECIAL = ("qu",)
CONSONANT_TRIGRAPHS = ("tch", "dge")
CONSONANT_BLENDS = (
    "bl", "br", "cl", "cr", "dr", "fl", "fr", "gl", "gr", "pl",
    "pr", "sk", "sl", "sm", "sn", "sp", "st", "tr", "nd", "nt",
    "mp", "ft", "ld", "lk", "scr", "spl", "spr", "str", "thr",
)
VOWEL_GRAPHEMES = (
    "ai", "ay", "ee", "ea", "oa", "oe", "ie", "igh", "ew", "oo",
    "au", "aw", "oi", "oy", "ou", "ow", "ough",
)


def _rules() -> tuple[PatternRule, ...]:
    entries: list[PatternRule] = []
    inventories = (
        (CONSONANT_DIGRAPHS, PatternFamily.CONSONANT_DIGRAPH,
         "candidate consonant digraph; pronunciation must validate function"),
        (CONSONANT_SPECIAL, PatternFamily.CONSONANT_SPECIAL,
         "special consonant spelling; not assumed to represent one phoneme"),
        (CONSONANT_TRIGRAPHS, PatternFamily.CONSONANT_TRIGRAPH,
         "candidate consonant trigraph; pronunciation must validate function"),
        (CONSONANT_BLENDS, PatternFamily.CONSONANT_BLEND,
         "candidate consonant blend; separate consonant sounds must be validated"),
        (VOWEL_GRAPHEMES, PatternFamily.VOWEL_GRAPHEME,
         "candidate vowel spelling; syllable and pronunciation may be ambiguous"),
    )
    for spellings, family, note in inventories:
        for spelling in spellings:
            entries.append(PatternRule(f"{family.value}:{spelling}", spelling, family, note))
    return tuple(entries)


DEFAULT_PATTERN_RULES = _rules()


def scan_patterns(
    word: NormalizedWord,
    rules: Iterable[PatternRule] = DEFAULT_PATTERN_RULES,
) -> tuple[PatternCandidate, ...]:
    """Return all matching spans, preserving duplicate/overlapping candidates.

    The scan is intentionally direct and exhaustive for short words. A match
    only records letters; callers must not treat it as a confirmed phonics
    classification without the required contextual evidence.
    """

    candidates: list[PatternCandidate] = []
    for rule in rules:
        start_at = 0
        while True:
            start = word.text.find(rule.spelling, start_at)
            if start < 0:
                break
            normalized_span = Span(start, start + len(rule.spelling))
            candidates.append(
                PatternCandidate(
                    rule_id=rule.rule_id,
                    spelling=rule.spelling,
                    family=rule.family,
                    normalized_span=normalized_span,
                    original_span=word.original_span(normalized_span),
                    note=rule.note,
                )
            )
            # Advance one character so repeated/overlapping occurrences survive.
            start_at = start + 1

    return tuple(sorted(
        candidates,
        key=lambda candidate: (
            candidate.normalized_span.start,
            candidate.normalized_span.end,
            candidate.family.value,
            candidate.rule_id,
        ),
    ))
