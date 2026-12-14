"""Internal evidence records shared by providers and category detectors."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .models import Category, Span


@dataclass(frozen=True, slots=True)
class PhonemeSpan:
    """Half-open indices into one pronunciation's phoneme tuple."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.start, int) or isinstance(self.start, bool)
            or not isinstance(self.end, int) or isinstance(self.end, bool)
        ):
            raise TypeError("PhonemeSpan indices must be integers")
        if self.start < 0 or self.end < self.start:
            raise ValueError("PhonemeSpan must have non-negative, ordered indices")


class SyllabificationMethod(str, Enum):
    PRONUNCIATION_LEXICON = "pronunciation_lexicon"
    SYLLABIFIER = "syllabifier"
    HEURISTIC = "heuristic"


class PhonemeKind(str, Enum):
    """Provider-declared broad role for a phoneme, independent of phoneset."""

    CONSONANT = "consonant"
    VOWEL = "vowel"
    OTHER = "other"


class PhonemeFeature(str, Enum):
    """Optional articulatory details needed by rules beyond broad phone kind."""

    LATERAL = "lateral"


class SilentERelation(str, Enum):
    LONG_VOWEL = "long_vowel"
    SOFT_CONSONANT = "soft_consonant"
    NON_LONG_EXCEPTION = "non_long_exception"


@dataclass(frozen=True, slots=True)
class Syllabification:
    """Syllable boundaries over a pronunciation's ordered phonemes."""

    syllables: tuple[PhonemeSpan, ...]
    method: SyllabificationMethod
    source: str

    def __post_init__(self) -> None:
        if not isinstance(self.method, SyllabificationMethod):
            raise TypeError("Syllabification method must use SyllabificationMethod")
        if not isinstance(self.source, str):
            raise TypeError("Syllabification source must be a string")
        if not self.source.strip():
            raise ValueError("Syllabification source must not be empty")
        if not isinstance(self.syllables, tuple) or any(
            not isinstance(syllable, PhonemeSpan) for syllable in self.syllables
        ):
            raise TypeError("Syllabification syllables must be a tuple of PhonemeSpan records")
        if not self.syllables:
            raise ValueError("Syllabification must contain at least one syllable span")
        previous_end = 0
        for syllable in self.syllables:
            if syllable.start != previous_end or syllable.end <= syllable.start:
                raise ValueError("Syllable spans must be non-empty, ordered, and contiguous")
            previous_end = syllable.end


@dataclass(frozen=True, slots=True)
class Pronunciation:
    """One provider-supplied pronunciation variant for a word."""

    word: str
    phonemes: tuple[str, ...]
    profile: str
    variant_id: str
    source: str
    syllabification: Syllabification | None = None
    phoneme_kinds: tuple[PhonemeKind, ...] | None = None
    phoneme_features: tuple[frozenset[PhonemeFeature], ...] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.word, str):
            raise TypeError("Pronunciation word must be a string")
        if not self.word:
            raise ValueError("Pronunciation word must not be empty")
        if not isinstance(self.phonemes, tuple) or any(
            not isinstance(phone, str) for phone in self.phonemes
        ):
            raise TypeError("Pronunciation phonemes must be a tuple of strings")
        if not self.phonemes or any(not phone for phone in self.phonemes):
            raise ValueError("Pronunciation must contain non-empty phoneme labels")
        if any(not isinstance(value, str) for value in (
            self.profile, self.variant_id, self.source,
        )):
            raise TypeError("Pronunciation profile, variant_id, and source must be strings")
        if not self.profile.strip() or not self.variant_id.strip() or not self.source.strip():
            raise ValueError("Pronunciation profile, variant_id, and source are required")
        if self.syllabification is not None and not isinstance(
            self.syllabification, Syllabification
        ):
            raise TypeError("Pronunciation syllabification must be Syllabification or None")
        if self.phoneme_kinds is not None and (
            not isinstance(self.phoneme_kinds, tuple)
            or any(not isinstance(kind, PhonemeKind) for kind in self.phoneme_kinds)
        ):
            raise TypeError("Phoneme kinds must be a tuple using the PhonemeKind enum")
        if self.phoneme_features is not None and (
            not isinstance(self.phoneme_features, tuple)
            or any(not isinstance(features, frozenset) for features in self.phoneme_features)
        ):
            raise TypeError("Phoneme features must be a tuple of frozensets")
        if self.phoneme_kinds is not None and len(self.phoneme_kinds) != len(self.phonemes):
            raise ValueError("Phoneme kinds must have one entry per phoneme")
        if self.phoneme_features is not None and len(self.phoneme_features) != len(self.phonemes):
            raise ValueError("Phoneme features must have one entry per phoneme")
        if self.phoneme_features is not None and any(
            not isinstance(feature, PhonemeFeature)
            for features in self.phoneme_features
            for feature in features
        ):
            raise ValueError("Phoneme features must use the PhonemeFeature enum")
        if self.syllabification and self.syllabification.syllables[-1].end != len(self.phonemes):
            raise ValueError("Syllabification must cover all pronunciation phonemes")


@dataclass(frozen=True, slots=True)
class AlignmentLink:
    """Relation between an original spelling span and a phoneme span.

    `phoneme_span=None` records a spelling span with no independent phoneme
    contribution. It must not be used for a letter that participates in a
    multi-letter pronounced grapheme; the alignment producer decides that.
    """

    grapheme_span: Span
    phoneme_span: PhonemeSpan | None
    rationale: str
    source: str

    def __post_init__(self) -> None:
        if not isinstance(self.grapheme_span, Span):
            raise TypeError("Alignment grapheme_span must be a Span")
        if self.phoneme_span is not None and not isinstance(self.phoneme_span, PhonemeSpan):
            raise TypeError("Alignment phoneme_span must be a PhonemeSpan or None")
        if not isinstance(self.rationale, str) or not isinstance(self.source, str):
            raise TypeError("Alignment rationale and source must be strings")
        if self.grapheme_span.start == self.grapheme_span.end:
            raise ValueError("Alignment grapheme spans must not be empty")
        if not self.rationale.strip() or not self.source.strip():
            raise ValueError("Alignment rationale and source must not be empty")


@dataclass(frozen=True, slots=True)
class GraphemePhonemeAlignment:
    """A provider/rule alignment tied to one pronunciation variant."""

    word: str
    pronunciation_variant: str
    links: tuple[AlignmentLink, ...]
    source: str

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) for value in (
            self.word, self.pronunciation_variant, self.source,
        )):
            raise TypeError("Alignment word, variant, and source must be strings")
        if not self.word or not self.pronunciation_variant or not self.source:
            raise ValueError("Alignment word, variant, and source are required")
        if not isinstance(self.links, tuple) or any(
            not isinstance(link, AlignmentLink) for link in self.links
        ):
            raise TypeError("Alignment links must be a tuple of AlignmentLink records")


@dataclass(frozen=True, slots=True)
class LexicalEntry:
    """Evidence that a spelling is a lexical item; not a phonics label."""

    word: str
    source: str
    lexical_id: str | None = None
    parts_of_speech: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.word, str) or not isinstance(self.source, str):
            raise TypeError("Lexical entry word and source must be strings")
        if not self.word or not self.source.strip():
            raise ValueError("Lexical entry word and source are required")
        if self.lexical_id is not None and not isinstance(self.lexical_id, str):
            raise TypeError("Lexical entry lexical_id must be a string or None")
        if not isinstance(self.parts_of_speech, tuple) or any(
            not isinstance(part, str) for part in self.parts_of_speech
        ):
            raise TypeError("Lexical entry parts_of_speech must be a tuple of strings")


@dataclass(frozen=True, slots=True)
class InflectionCandidate:
    """Validated inflection with original spans and grammatical function.

    `suffix` is the surface suffix text covered by `suffix_span`. `base` is
    the lexical base and may differ from the surface text in `base_span` when
    an orthographic alternation applies (for example, dropping final e).
    """

    word: str
    base: str
    suffix: str
    inflection: str
    base_span: Span
    suffix_span: Span
    source: str
    rationale: str

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) for value in (
            self.word, self.base, self.suffix, self.inflection, self.source, self.rationale,
        )):
            raise TypeError("Inflection candidate text fields must be strings")
        if not isinstance(self.base_span, Span) or not isinstance(self.suffix_span, Span):
            raise TypeError("Inflection candidate spans must use Span records")
        if not all((self.word, self.base, self.suffix, self.inflection, self.source)):
            raise ValueError("Inflection candidate fields must not be empty")
        if not self.rationale.strip():
            raise ValueError("Inflection rationale must not be empty")


@dataclass(frozen=True, slots=True)
class CompoundComponent:
    """One lexical component of a closed compound, with source offsets."""

    word: str
    span: Span

    def __post_init__(self) -> None:
        if not isinstance(self.word, str) or not isinstance(self.span, Span):
            raise TypeError("Compound component needs a string word and Span")
        if not self.word or self.span.start == self.span.end:
            raise ValueError("Compound components need a word and non-empty span")


@dataclass(frozen=True, slots=True)
class CompoundCandidate:
    """Provider-attested closed compound analysis."""

    word: str
    components: tuple[CompoundComponent, ...]
    source: str
    rationale: str

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) for value in (
            self.word, self.source, self.rationale,
        )):
            raise TypeError("Compound candidate word, source, and rationale must be strings")
        if not isinstance(self.components, tuple) or any(
            not isinstance(component, CompoundComponent) for component in self.components
        ):
            raise TypeError("Compound components must be a tuple of CompoundComponent records")
        if len(self.components) < 2:
            raise ValueError("A compound must contain at least two components")
        if not self.word or not self.source.strip() or not self.rationale.strip():
            raise ValueError("Compound word, source, and rationale are required")
        previous_end = 0
        for component in self.components:
            if component.span.start < previous_end:
                raise ValueError("Compound component spans must be ordered and non-overlapping")
            previous_end = component.span.end


@dataclass(frozen=True, slots=True)
class SilentEPatternCandidate:
    """Provider-validated relation between a vowel, consonant(s), and final e."""

    word: str
    vowel_span: Span
    consonant_span: Span
    silent_e_span: Span
    pronunciation_variant: str
    relation: SilentERelation
    source: str
    rationale: str

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) for value in (
            self.word, self.pronunciation_variant, self.source, self.rationale,
        )):
            raise TypeError("Silent-e candidate text fields must be strings")
        if any(not isinstance(span, Span) for span in (
            self.vowel_span, self.consonant_span, self.silent_e_span,
        )):
            raise TypeError("Silent-e candidate spans must use Span records")
        if not self.word or not self.pronunciation_variant or not self.source:
            raise ValueError("Silent-e candidate word, variant, and source are required")
        if not self.rationale.strip():
            raise ValueError("Silent-e candidate rationale must not be empty")
        if not isinstance(self.relation, SilentERelation):
            raise ValueError("Silent-e relation must use the SilentERelation enum")
        if self.silent_e_span.end - self.silent_e_span.start != 1:
            raise ValueError("Silent-e span must identify exactly one final letter")
        if self.vowel_span.start >= self.vowel_span.end:
            raise ValueError("Silent-e candidate needs a non-empty vowel span")
        if self.consonant_span.start >= self.consonant_span.end:
            raise ValueError("Silent-e candidate needs a non-empty consonant span")
        if not (
            self.vowel_span.start < self.vowel_span.end
            and self.vowel_span.end <= self.consonant_span.start
            and self.consonant_span.end == self.silent_e_span.start
        ):
            raise ValueError("Silent-e spans must be ordered vowel, consonant, final e")


@dataclass(frozen=True, slots=True)
class PronunciationPatternCandidate:
    """Provider-validated pronunciation-dependent category occurrence."""

    category: Category
    word: str
    grapheme_span: Span
    phoneme_span: PhonemeSpan
    pronunciation_variant: str
    syllable_index: int | None
    source: str
    rationale: str
    rule_inventory_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.category, Category):
            raise TypeError("Pronunciation pattern category must use the Category enum")
        if any(not isinstance(value, str) for value in (
            self.word, self.pronunciation_variant, self.source, self.rationale,
        )):
            raise TypeError("Pronunciation pattern text fields must be strings")
        if not isinstance(self.grapheme_span, Span) or not isinstance(
            self.phoneme_span, PhonemeSpan
        ):
            raise TypeError("Pronunciation pattern spans must use Span records")
        if self.syllable_index is not None and (
            not isinstance(self.syllable_index, int) or isinstance(self.syllable_index, bool)
        ):
            raise TypeError("Pronunciation pattern syllable_index must be an integer or None")
        if self.rule_inventory_id is not None and not isinstance(self.rule_inventory_id, str):
            raise TypeError("rule_inventory_id must be a string or None")
        if self.category not in (
            Category.R_CONTROLLED_VOWEL, Category.DIPHTHONG, Category.IRREGULAR_WORD
        ):
            raise ValueError("Pronunciation pattern candidate has an unsupported category")
        if not self.word or not self.pronunciation_variant or not self.source:
            raise ValueError("Pronunciation pattern candidate fields must not be empty")
        if not self.rationale.strip():
            raise ValueError("Pronunciation pattern candidate rationale is required")
        if self.grapheme_span.start == self.grapheme_span.end:
            raise ValueError("Pronunciation pattern candidate span must not be empty")
        if self.phoneme_span.start == self.phoneme_span.end:
            raise ValueError("Pronunciation pattern candidate phoneme span must not be empty")
        if self.syllable_index is not None and self.syllable_index < 0:
            raise ValueError("Pronunciation pattern candidate syllable index must be non-negative")
        if (
            self.category in (Category.R_CONTROLLED_VOWEL, Category.DIPHTHONG)
            and self.syllable_index is None
        ):
            raise ValueError("Syllable-level sound patterns require a syllable index")
        if self.category is Category.IRREGULAR_WORD and not (self.rule_inventory_id or "").strip():
            raise ValueError("Irregular-word evidence requires a regular rule inventory id")
