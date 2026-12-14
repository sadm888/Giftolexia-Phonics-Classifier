"""Explicit, versioned JSON mapping for public analysis results.

Schema version 1.0 is provisional until the Reading App team approves the
proposal in ``planning/41-json-serialization-contract.md``. This module avoids
implicit dataclass conversion so field names and enum encodings stay visible.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from .models import (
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
from ._input import normalize_word

SCHEMA_VERSION = "1.0"


def _span_to_dict(span: Span | None) -> dict[str, int] | None:
    if span is None:
        return None
    return {"start": span.start, "end": span.end}


def _finding_to_dict(finding: Finding) -> dict[str, object]:
    return {
        "category": finding.category.value,
        "granularity": finding.granularity.value,
        "status": finding.status.value,
        "span": _span_to_dict(finding.span),
        "matched_text": finding.matched_text,
        "syllable_index": finding.syllable_index,
        "pronunciation_variant": finding.pronunciation_variant,
        "rationale": finding.rationale,
        "evidence_sources": list(finding.evidence_sources),
        "details": {key: finding.details[key] for key in sorted(finding.details)},
    }


def _category_to_dict(result: CategoryResult) -> dict[str, object]:
    return {
        "category": result.category.value,
        "status": result.status.value,
        "findings": [_finding_to_dict(finding) for finding in result.findings],
        "explanation": result.explanation,
    }


def _word_to_dict(result: WordAnalysis) -> dict[str, object]:
    return {
        "original_word": result.original_word,
        "normalized_word": result.normalized_word,
        "status": result.status.value,
        "categories": [_category_to_dict(item) for item in result.categories],
        "diagnostics": list(result.diagnostics),
    }


def analysis_to_dict(
    result: WordAnalysis | AssessmentAnalysis,
) -> dict[str, object]:
    """Convert a public result to the explicit provisional v1 JSON shape."""

    if isinstance(result, WordAnalysis):
        payload = {
            "schema_version": SCHEMA_VERSION,
            "result_type": "word_analysis",
            **_word_to_dict(result),
        }
    elif isinstance(result, AssessmentAnalysis):
        payload = {
            "schema_version": SCHEMA_VERSION,
            "result_type": "assessment_analysis",
            "words": [_word_to_dict(word) for word in result.words],
            "diagnostics": list(result.diagnostics),
        }
    else:
        raise TypeError("result must be a WordAnalysis or AssessmentAnalysis")
    analysis_from_dict(payload)
    return payload


def analysis_to_json(
    result: WordAnalysis | AssessmentAnalysis,
    *,
    indent: int | None = None,
) -> str:
    """Serialize a public result as UTF-8-friendly JSON text."""

    if indent is not None and (not isinstance(indent, int) or isinstance(indent, bool) or indent < 0):
        raise ValueError("indent must be a non-negative integer or None")
    return json.dumps(
        analysis_to_dict(result),
        ensure_ascii=False,
        allow_nan=False,
        indent=indent,
    )


def _mapping(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise ValueError(f"{path} must be an object with string keys")
    return value


def _array(value: object, path: str) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"{path} must be an array")
    return value


def _string(value: object, path: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{path} must be a string")
    return value


def _optional_string(value: object, path: str) -> str | None:
    if value is None:
        return None
    return _string(value, path)


def _enum(enum_type: type[Any], value: object, path: str) -> Any:
    try:
        return enum_type(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{path} has an unknown value") from error


def _span_from_dict(value: object, path: str) -> Span | None:
    if value is None:
        return None
    data = _mapping(value, path)
    start = data.get("start")
    end = data.get("end")
    if (
        not isinstance(start, int) or isinstance(start, bool)
        or not isinstance(end, int) or isinstance(end, bool)
    ):
        raise ValueError(f"{path} start/end must be integers")
    try:
        return Span(start, end)
    except ValueError as error:
        raise ValueError(f"{path} is invalid") from error


def _finding_from_dict(value: object, path: str) -> Finding:
    data = _mapping(value, path)
    sources = tuple(
        _string(source, f"{path}.evidence_sources[{index}]")
        for index, source in enumerate(_array(data.get("evidence_sources"), f"{path}.evidence_sources"))
    )
    raw_index = data.get("syllable_index")
    if raw_index is not None and (
        not isinstance(raw_index, int) or isinstance(raw_index, bool)
    ):
        raise ValueError(f"{path}.syllable_index must be an integer or null")
    raw_details = _mapping(data.get("details"), f"{path}.details")
    details = {
        key: _string(item, f"{path}.details.{key}")
        for key, item in raw_details.items()
    }
    return Finding(
        category=_enum(Category, data.get("category"), f"{path}.category"),
        granularity=_enum(Granularity, data.get("granularity"), f"{path}.granularity"),
        status=_enum(AnalysisStatus, data.get("status"), f"{path}.status"),
        span=_span_from_dict(data.get("span"), f"{path}.span"),
        matched_text=_optional_string(data.get("matched_text"), f"{path}.matched_text"),
        syllable_index=raw_index,
        pronunciation_variant=_optional_string(
            data.get("pronunciation_variant"), f"{path}.pronunciation_variant"
        ),
        rationale=_string(data.get("rationale"), f"{path}.rationale"),
        evidence_sources=sources,
        details=details,
    )


def _category_from_dict(value: object, path: str) -> CategoryResult:
    data = _mapping(value, path)
    findings = tuple(
        _finding_from_dict(item, f"{path}.findings[{index}]")
        for index, item in enumerate(_array(data.get("findings"), f"{path}.findings"))
    )
    return CategoryResult(
        category=_enum(Category, data.get("category"), f"{path}.category"),
        status=_enum(AnalysisStatus, data.get("status"), f"{path}.status"),
        findings=findings,
        explanation=_optional_string(data.get("explanation"), f"{path}.explanation"),
    )


def _word_from_dict(value: object, path: str) -> WordAnalysis:
    data = _mapping(value, path)
    categories = tuple(
        _category_from_dict(item, f"{path}.categories[{index}]")
        for index, item in enumerate(_array(data.get("categories"), f"{path}.categories"))
    )
    diagnostics = tuple(
        _string(item, f"{path}.diagnostics[{index}]")
        for index, item in enumerate(_array(data.get("diagnostics"), f"{path}.diagnostics"))
    )
    original_word = _string(data.get("original_word"), f"{path}.original_word")
    normalized_word = _string(data.get("normalized_word"), f"{path}.normalized_word")
    status = _enum(WordStatus, data.get("status"), f"{path}.status")
    if status is WordStatus.INVALID_INPUT:
        if normalized_word or categories:
            raise ValueError(f"{path} invalid-input results need an empty normalized word and categories")
        try:
            normalize_word(original_word)
        except ValueError:
            pass
        else:
            raise ValueError(f"{path}.original_word is valid but status is invalid_input")
    else:
        try:
            expected_word = normalize_word(original_word)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{path}.original_word is invalid for a non-invalid result") from error
        if normalized_word != expected_word.text:
            raise ValueError(f"{path}.normalized_word does not match the original word")
        for category_index, category in enumerate(categories):
            for finding_index, finding in enumerate(category.findings):
                span = finding.span
                if span is None:
                    continue
                finding_path = (
                    f"{path}.categories[{category_index}].findings[{finding_index}]"
                )
                if span.end > len(original_word):
                    raise ValueError(f"{finding_path}.span exceeds original_word")
                if (
                    finding.matched_text is not None
                    and original_word[span.start:span.end] != finding.matched_text
                ):
                    raise ValueError(f"{finding_path}.matched_text does not match its span")
    return WordAnalysis(
        original_word=original_word,
        normalized_word=normalized_word,
        status=status,
        categories=categories,
        diagnostics=diagnostics,
    )


def analysis_from_dict(value: object) -> WordAnalysis | AssessmentAnalysis:
    """Parse and validate a mapping using the provisional v1 schema."""

    data = _mapping(value, "analysis")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("analysis.schema_version must be '1.0'")
    result_type = data.get("result_type")
    if result_type == "word_analysis":
        return _word_from_dict(data, "analysis")
    if result_type == "assessment_analysis":
        words = tuple(
            _word_from_dict(item, f"analysis.words[{index}]")
            for index, item in enumerate(_array(data.get("words"), "analysis.words"))
        )
        diagnostics = tuple(
            _string(item, f"analysis.diagnostics[{index}]")
            for index, item in enumerate(_array(data.get("diagnostics"), "analysis.diagnostics"))
        )
        return AssessmentAnalysis(words=words, diagnostics=diagnostics)
    raise ValueError("analysis.result_type must be 'word_analysis' or 'assessment_analysis'")


def analysis_from_json(value: str) -> WordAnalysis | AssessmentAnalysis:
    """Parse JSON text into a validated public result model."""

    if not isinstance(value, str):
        raise TypeError("value must be a JSON string")
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError("value is not valid JSON") from error
    return analysis_from_dict(parsed)


__all__ = [
    "SCHEMA_VERSION",
    "analysis_from_dict",
    "analysis_from_json",
    "analysis_to_dict",
    "analysis_to_json",
]
