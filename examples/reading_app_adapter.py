"""Example in-process adapter for a Reading App backend.

The host calls this only after its passage comparison identifies actual word
errors. Host record keys stay alongside the call and are never passed into the
classifier. This example intentionally supplies no pronunciation provider.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Hashable

from phonics_classifier import (
    AnalysisConfig,
    AnalysisProviders,
    WordAnalysis,
    analyze_assessment,
)


@dataclass(frozen=True, slots=True)
class ConfirmedWordError:
    """Host-side association for an error already confirmed by the app."""

    record_key: Hashable
    expected_word: str


@dataclass(frozen=True, slots=True)
class AssociatedAnalysis:
    """Host-local key paired with the classifier's per-word result."""

    record_key: Hashable
    analysis: WordAnalysis


def analyze_confirmed_errors(
    errors: Iterable[ConfirmedWordError],
    *,
    config: AnalysisConfig | None = None,
    providers: AnalysisProviders | None = None,
) -> tuple[AssociatedAnalysis, ...]:
    """Analyze error words in order and preserve their host-side association.

    Only expected spellings are passed to ``analyze_assessment``. The host key
    remains in this adapter so duplicate words can still be associated with
    their original error records.
    """

    items = tuple(errors)
    result = analyze_assessment(
        (item.expected_word for item in items),
        config=config,
        providers=providers,
    )
    return tuple(
        AssociatedAnalysis(item.record_key, word_result)
        for item, word_result in zip(items, result.words, strict=True)
    )


if __name__ == "__main__":
    # Example host records; the keys are kept outside the classifier inputs.
    sample_errors = (
        ConfirmedWordError(record_key="error-row-17", expected_word="ship"),
        ConfirmedWordError(record_key="error-row-22", expected_word="sunflower"),
    )
    for associated in analyze_confirmed_errors(sample_errors):
        print(associated.record_key, associated.analysis.status.value)
