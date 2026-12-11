"""Public, dependency-free data types for phonics analysis results."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping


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
        if not self.rationale.strip():
            raise ValueError("Finding rationale must not be empty")
        if self.syllable_index is not None and self.syllable_index < 0:
            raise ValueError("syllable_index must be zero-based and non-negative")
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
        category_ids = [result.category for result in self.categories]
        if len(category_ids) != len(set(category_ids)):
            raise ValueError("A WordAnalysis may contain only one CategoryResult per category")


@dataclass(frozen=True, slots=True)
class AssessmentAnalysis:
    """Ordered word results for one caller-defined assessment batch."""

    words: tuple[WordAnalysis, ...]
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    """Optional analysis settings; unset pronunciation profile means unspecified."""

    pronunciation_profile: str | None = None
    include_not_found: bool = True
    provider_options: Mapping[str, str] = field(default_factory=dict)
