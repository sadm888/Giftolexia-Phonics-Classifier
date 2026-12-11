"""Reusable English phonics classification package."""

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
    "AnalysisStatus",
    "AssessmentAnalysis",
    "Category",
    "CategoryResult",
    "Finding",
    "Granularity",
    "Span",
    "WordAnalysis",
    "WordStatus",
]
