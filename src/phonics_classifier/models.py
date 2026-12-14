"""Public, dependency-free data types for phonics analysis results."""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Mapping


class _FrozenDetails(Mapping[str, str]):
    """Immutable details mapping that remains compatible with dataclass copying."""

    __slots__ = ("_data",)

    def __init__(self, values: Mapping[str, str]) -> None:
        object.__setattr__(self, "_data", MappingProxyType(dict(values)))

    def __getitem__(self, key: str) -> str:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Finding details are immutable")

    def __deepcopy__(self, memo: dict[int, object]) -> dict[str, str]:
        copied = deepcopy(dict(self._data), memo)
        return copied

    def __reduce__(self):
        return (type(self), (dict(self._data),))


class Category(str, Enum):
    """The 16 phonics categories requested for the initial classifier."""

    CVC = "cvc"
    CVCC = "cvcc"
    CONSONANT_BLEND = "consonant_blend"
    CONSONANT_DIGRAPH = "consonant_digraph"
    VOWEL_TEAM = "vowel_team"
    SILENT_E = "silent_e"
    R_CONTROLLED_VOWEL = "r_controlled_vowel"
    CLOSED_SYLLABLE = "closed_syllable"
    OPEN_SYLLABLE = "open_syllable"
    CONSONANT_LE_SYLLABLE = "consonant_le_syllable"
    DIPHTHONG = "diphthong"
    SILENT_LETTER = "silent_letter"
    MULTISYLLABIC_WORD = "multisyllabic_word"
    INFLECTIONAL_ENDING = "inflectional_ending"
    COMPOUND_WORD = "compound_word"
    IRREGULAR_WORD = "irregular_word"


class Granularity(str, Enum):
    """The linguistic unit described by a finding."""

    SEGMENT = "segment"
    SYLLABLE = "syllable"
    WORD = "word"


class AnalysisStatus(str, Enum):
    """Outcome for a category, including cases where evidence is missing."""

    SUPPORTED = "supported"
    NOT_FOUND = "not_found"
    UNCERTAIN = "uncertain"
    UNAVAILABLE = "unavailable"


class WordStatus(str, Enum):
    """Overall processing outcome for one input word."""

    ANALYZED = "analyzed"
    INVALID_INPUT = "invalid_input"
    PARTIAL = "partial"
    ANALYSIS_ERROR = "analysis_error"


@dataclass(frozen=True, slots=True)
class Span:
    """Half-open character offsets into the caller's original input string."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.start, int) or isinstance(self.start, bool)
            or not isinstance(self.end, int) or isinstance(self.end, bool)
        ):
            raise TypeError("Span offsets must be integers")
        if self.start < 0 or self.end < self.start:
            raise ValueError("Span must have non-negative, ordered offsets")


@dataclass(frozen=True, slots=True)
class Finding:
    """One evidence-backed occurrence of a category."""

    category: Category
    granularity: Granularity
    status: AnalysisStatus
    rationale: str
    span: Span | None = None
    matched_text: str | None = None
    syllable_index: int | None = None
    pronunciation_variant: str | None = None
    evidence_sources: tuple[str, ...] = ()
    details: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.category, Category):
            raise TypeError("Finding category must use the Category enum")
        if not isinstance(self.granularity, Granularity):
            raise TypeError("Finding granularity must use the Granularity enum")
        if not isinstance(self.status, AnalysisStatus):
            raise TypeError("Finding status must use the AnalysisStatus enum")
        if not isinstance(self.rationale, str):
            raise TypeError("Finding rationale must be a string")
        if not self.rationale.strip():
            raise ValueError("Finding rationale must not be empty")
        if self.span is not None and not isinstance(self.span, Span):
            raise TypeError("Finding span must be a Span or None")
        if self.span is not None and self.span.start == self.span.end:
            raise ValueError("Finding spans must be non-empty")
        if self.matched_text is not None and not isinstance(self.matched_text, str):
            raise TypeError("Finding matched_text must be a string or None")
        if self.syllable_index is not None and (
            not isinstance(self.syllable_index, int) or isinstance(self.syllable_index, bool)
        ):
            raise TypeError("syllable_index must be an integer or None")
        if self.syllable_index is not None and self.syllable_index < 0:
            raise ValueError("syllable_index must be zero-based and non-negative")
        if (
            self.pronunciation_variant is not None
            and not isinstance(self.pronunciation_variant, str)
        ):
            raise TypeError("pronunciation_variant must be a string or None")
        if not isinstance(self.evidence_sources, tuple) or any(
            not isinstance(source, str) for source in self.evidence_sources
        ):
            raise TypeError("evidence_sources must be a tuple of strings")
        if not isinstance(self.details, Mapping) or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in self.details.items()
        ):
            raise TypeError("details must be a mapping of strings to strings")
        object.__setattr__(self, "details", _FrozenDetails(self.details))
        if self.status is not AnalysisStatus.SUPPORTED:
            raise ValueError("Findings represent supported occurrences; use CategoryResult for other statuses")


@dataclass(frozen=True, slots=True)
class CategoryResult:
    """Status and zero or more supported occurrences for one category."""

    category: Category
    status: AnalysisStatus
    findings: tuple[Finding, ...] = ()
    explanation: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.category, Category):
            raise TypeError("CategoryResult category must use the Category enum")
        if not isinstance(self.status, AnalysisStatus):
            raise TypeError("CategoryResult status must use the AnalysisStatus enum")
        if not isinstance(self.findings, tuple) or any(
            not isinstance(finding, Finding) for finding in self.findings
        ):
            raise TypeError("CategoryResult findings must be a tuple of Finding records")
        if self.explanation is not None and not isinstance(self.explanation, str):
            raise TypeError("CategoryResult explanation must be a string or None")
        if any(finding.category is not self.category for finding in self.findings):
            raise ValueError("All findings must match the CategoryResult category")
        if self.status is AnalysisStatus.SUPPORTED and not self.findings:
            raise ValueError("Supported category results require at least one finding")
        if self.status is not AnalysisStatus.SUPPORTED and self.findings:
            raise ValueError("Only supported category results may contain findings")


@dataclass(frozen=True, slots=True)
class WordAnalysis:
    """Results for one expected word, retaining the exact original input."""

    original_word: str
    normalized_word: str
    status: WordStatus
    categories: tuple[CategoryResult, ...]
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.original_word, str) or not isinstance(self.normalized_word, str):
            raise TypeError("WordAnalysis original and normalized words must be strings")
        if not isinstance(self.status, WordStatus):
            raise TypeError("WordAnalysis status must use the WordStatus enum")
        if not isinstance(self.categories, tuple) or any(
            not isinstance(result, CategoryResult) for result in self.categories
        ):
            raise TypeError("WordAnalysis categories must be a tuple of CategoryResult records")
        if not isinstance(self.diagnostics, tuple) or any(
            not isinstance(message, str) for message in self.diagnostics
        ):
            raise TypeError("WordAnalysis diagnostics must be a tuple of strings")
        if self.status is WordStatus.INVALID_INPUT:
            if self.normalized_word or self.categories:
                raise ValueError(
                    "Invalid-input results must have an empty normalized word and categories"
                )
            # Import at validation time to avoid the module dependency cycle:
            # _input imports Span from this module.
            from ._input import normalize_word

            try:
                normalize_word(self.original_word)
            except ValueError:
                pass
            else:
                raise ValueError("Invalid-input results must contain an invalid original_word")
        elif self.normalized_word != self.original_word.casefold():
            raise ValueError("normalized_word must be the case-folded original_word")
        else:
            for category in self.categories:
                for finding in category.findings:
                    span = finding.span
                    if span is None:
                        continue
                    if span.end > len(self.original_word):
                        raise ValueError("Finding span exceeds original_word")
                    if (
                        finding.matched_text is not None
                        and self.original_word[span.start:span.end] != finding.matched_text
                    ):
                        raise ValueError("Finding matched_text does not match its original_word span")
        has_unresolved_categories = any(
            result.status in (AnalysisStatus.UNCERTAIN, AnalysisStatus.UNAVAILABLE)
            for result in self.categories
        )
        if self.status is WordStatus.PARTIAL and not has_unresolved_categories:
            raise ValueError("Partial results require at least one uncertain or unavailable category")
        if self.status is WordStatus.ANALYZED and has_unresolved_categories:
            raise ValueError("Analyzed results cannot contain uncertain or unavailable categories")
        category_ids = [result.category for result in self.categories]
        if len(category_ids) != len(set(category_ids)):
            raise ValueError("A WordAnalysis may contain only one CategoryResult per category")


@dataclass(frozen=True, slots=True)
class AssessmentAnalysis:
    """Ordered word results for one caller-defined assessment batch."""

    words: tuple[WordAnalysis, ...]
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.words, tuple) or any(
            not isinstance(word, WordAnalysis) for word in self.words
        ):
            raise TypeError("AssessmentAnalysis words must be a tuple of WordAnalysis records")
        if not isinstance(self.diagnostics, tuple) or any(
            not isinstance(message, str) for message in self.diagnostics
        ):
            raise TypeError("AssessmentAnalysis diagnostics must be a tuple of strings")


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    """Core analysis settings; provider-specific options belong to adapters."""

    pronunciation_profile: str | None = None
    include_not_found: bool = True

    def __post_init__(self) -> None:
        if self.pronunciation_profile is not None:
            if not isinstance(self.pronunciation_profile, str):
                raise TypeError("pronunciation_profile must be a string or None")
            if not self.pronunciation_profile.strip():
                raise ValueError("pronunciation_profile must be a non-empty profile name")
            object.__setattr__(
                self, "pronunciation_profile", self.pronunciation_profile.strip()
            )
        if not isinstance(self.include_not_found, bool):
            raise TypeError("include_not_found must be a boolean")
