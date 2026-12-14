from __future__ import annotations

import unittest
from unittest.mock import patch

from examples import reading_app_adapter
from examples.reading_app_adapter import (
    ConfirmedWordError,
    analyze_confirmed_errors,
)
from phonics_classifier import WordStatus


class ReadingAppAdapterTests(unittest.TestCase):
    def test_host_record_keys_and_duplicate_word_order_are_preserved(self) -> None:
        errors = (
            ConfirmedWordError(record_key="row-1", expected_word="ship"),
            ConfirmedWordError(record_key="row-2", expected_word="ship"),
            ConfirmedWordError(record_key=("row", 3), expected_word="sunflower"),
        )

        results = analyze_confirmed_errors(iter(errors))

        self.assertEqual(tuple(item.record_key for item in results), ("row-1", "row-2", ("row", 3)))
        self.assertEqual(
            tuple(item.analysis.original_word for item in results),
            ("ship", "ship", "sunflower"),
        )
        self.assertTrue(all(item.analysis.status is WordStatus.PARTIAL for item in results))

    def test_invalid_word_stays_associated_with_its_host_record(self) -> None:
        results = analyze_confirmed_errors((
            ConfirmedWordError(record_key="invalid-row", expected_word="two words"),
        ))

        self.assertEqual(results[0].record_key, "invalid-row")
        self.assertEqual(results[0].analysis.status, WordStatus.INVALID_INPUT)

    def test_empty_error_batch_returns_no_associations(self) -> None:
        self.assertEqual(analyze_confirmed_errors(()), ())

    def test_only_expected_words_cross_the_classifier_boundary(self) -> None:
        observed_words: list[tuple[object, ...]] = []
        original_analyze = reading_app_adapter.analyze_assessment

        def inspect_call(words, **kwargs):
            materialized = tuple(words)
            observed_words.append(materialized)
            return original_analyze(materialized, **kwargs)

        errors = (
            ConfirmedWordError(record_key="private-error-row-1", expected_word="ship"),
            ConfirmedWordError(record_key="private-error-row-2", expected_word="cat"),
        )
        with patch.object(reading_app_adapter, "analyze_assessment", side_effect=inspect_call):
            results = analyze_confirmed_errors(errors)

        self.assertEqual(observed_words, [("ship", "cat")])
        self.assertEqual(tuple(item.record_key for item in results),
                         ("private-error-row-1", "private-error-row-2"))


if __name__ == "__main__":
    unittest.main()
