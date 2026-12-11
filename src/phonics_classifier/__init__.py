"""Reusable English phonics classification package."""

from ._analysis import analyze_assessment, analyze_word
from ._pipeline import AnalysisProviders
from .models import (
    AnalysisConfig,
    AnalysisStatus,
    AssessmentAnalysis,
    Category,
    CategoryResult,
    Finding,
    Granularity,
    Span,
    WordAnalysis,
    WordStatus,
)

__version__ = "0.1.0"

__all__ = [
    "AnalysisConfig",
    "AnalysisProviders",
    "AnalysisStatus",
    "AssessmentAnalysis",
    "Category",
    "CategoryResult",
    "Finding",
    "Granularity",
    "Span",
    "WordAnalysis",
    "WordStatus",
    "analyze_assessment",
    "analyze_word",
]
