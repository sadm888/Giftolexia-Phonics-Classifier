from __future__ import annotations

import unittest
from dataclasses import asdict

from phonics_classifier import (
    AnalysisConfig,
    AnalysisStatus,
    Category,
    CategoryResult,
    Finding,
    Granularity,
    NormalizedWord,
    Span,
    WordStatus,
    WordAnalysis,
    analysis_from_dict,
    analysis_from_json,
    analysis_to_dict,
    analysis_to_json,
    analyze_assessment,
    analyze_word,
    normalize_word,
    Span,
)


class PublicAnalysisContractTests(unittest.TestCase):
    def test_word_analysis_returns_all_categories_without_claiming_missing_evidence(self) -> None:
        result = analyze_word("ship")

        self.assertEqual(result.status, WordStatus.PARTIAL)
        self.assertEqual({item.category for item in result.categories}, set(Category))
        self.assertTrue(any(item.status is AnalysisStatus.UNAVAILABLE for item in result.categories))

    def test_invalid_word_is_returned_as_invalid_input(self) -> None:
        result = analyze_word("two words")

        self.assertEqual(result.status, WordStatus.INVALID_INPUT)
        self.assertEqual(result.categories, ())
        self.assertEqual(result.normalized_word, "")

    def test_non_string_word_raises_type_error(self) -> None:
        with self.assertRaises(TypeError):
            analyze_word(42)  # type: ignore[arg-type]

    def test_batch_preserves_order_and_does_not_keep_bad_item_repr(self) -> None:
        result = analyze_assessment(iter(["Cat", object(), "cat"]))

        self.assertEqual(len(result.words), 3)
        self.assertEqual(result.words[0].original_word, "Cat")
        self.assertEqual(result.words[2].original_word, "cat")
        self.assertEqual(result.words[1].status, WordStatus.INVALID_INPUT)
        self.assertEqual(result.words[1].original_word, "")

    def test_bare_string_is_not_accepted_as_an_assessment_iterable(self) -> None:
        with self.assertRaises(TypeError):
            analyze_assessment("ship")

    def test_public_json_round_trip(self) -> None:
        result = analyze_assessment(["ship", "two words"])

        restored = analysis_from_json(analysis_to_json(result))
        self.assertEqual(restored, result)

    def test_json_parser_rejects_invalid_text_and_unknown_schema(self) -> None:
        with self.assertRaises(ValueError):
            analysis_from_json("{")
        with self.assertRaises(ValueError):
            analysis_from_json('{"schema_version":"99"}')

    def test_analysis_config_rejects_blank_profile(self) -> None:
        with self.assertRaises(ValueError):
            AnalysisConfig(pronunciation_profile="  ")

    def test_analysis_config_strips_profile_boundary_whitespace(self) -> None:
        config = AnalysisConfig(pronunciation_profile="  en-IN  ")

        self.assertEqual(config.pronunciation_profile, "en-IN")

    def test_casefold_expansion_preserves_original_character_offsets(self) -> None:
        normalized = normalize_word("Straße")

        self.assertEqual(normalized.text, "strasse")
        self.assertEqual(normalized.original_span(Span(4, 6)), Span(4, 5))

    def test_normalized_word_rejects_inconsistent_text_or_source_offsets(self) -> None:
        valid = normalize_word("Straße")
        self.assertEqual(
            NormalizedWord(valid.original, valid.text, valid.original_spans), valid
        )

        with self.assertRaisesRegex(ValueError, "case-folded original"):
            NormalizedWord("cat", "dog", (Span(0, 1), Span(1, 2), Span(2, 3)))
        with self.assertRaisesRegex(ValueError, "map each folded character"):
            NormalizedWord("cat", "cat", (Span(0, 1), Span(0, 1), Span(2, 3)))
        with self.assertRaisesRegex(TypeError, "tuple of Span"):
            NormalizedWord("cat", "cat", [Span(0, 1), Span(1, 2), Span(2, 3)])  # type: ignore[arg-type]
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            NormalizedWord("", "", ())
        with self.assertRaisesRegex(ValueError, "no whitespace"):
            NormalizedWord("two words", "two words", ())

    def test_curly_apostrophe_is_not_an_allowed_word_separator(self) -> None:
        result = analyze_word("can’t")

        self.assertEqual(result.status, WordStatus.INVALID_INPUT)
        self.assertTrue(any("unsupported character" in message for message in result.diagnostics))
        self.assertEqual(normalize_word("can't").text, "can't")

    def test_serialization_preserves_original_unicode_span_offsets(self) -> None:
        finding = Finding(
            category=Category.VOWEL_TEAM, granularity=Granularity.SEGMENT,
            status=AnalysisStatus.SUPPORTED, rationale="synthetic serializer fixture",
            span=Span(4, 5), matched_text="ß", evidence_sources=("test-fixture",),
        )
        result = WordAnalysis(
            original_word="Straße", normalized_word="strasse", status=WordStatus.ANALYZED,
            categories=(CategoryResult(Category.VOWEL_TEAM, AnalysisStatus.SUPPORTED, (finding,)),),
        )

        restored = analysis_from_json(analysis_to_json(result))

        self.assertEqual(restored, result)
        self.assertEqual(restored.categories[0].findings[0].span, Span(4, 5))

    def test_serialization_preserves_spanless_and_duplicate_findings_and_ignores_extra_fields(self) -> None:
        finding = Finding(
            category=Category.MULTISYLLABIC_WORD, granularity=Granularity.WORD,
            status=AnalysisStatus.SUPPORTED, rationale="synthetic serializer fixture",
            details={"syllable_count": "2"},
        )
        result = WordAnalysis(
            original_word="paper", normalized_word="paper", status=WordStatus.ANALYZED,
            categories=(CategoryResult(
                Category.MULTISYLLABIC_WORD, AnalysisStatus.SUPPORTED, (finding, finding),
            ),),
        )
        payload = analysis_to_dict(result)
        payload["compatible_future_field"] = {"ignored": True}

        restored = analysis_from_dict(payload)

        self.assertEqual(restored, result)
        self.assertEqual(len(restored.categories[0].findings), 2)
        self.assertIsNone(restored.categories[0].findings[0].span)

    def test_public_models_reject_empty_or_out_of_word_finding_spans(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-empty"):
            Finding(
                category=Category.CVC, granularity=Granularity.SYLLABLE,
                status=AnalysisStatus.SUPPORTED, rationale="invalid empty-span fixture",
                span=Span(0, 0),
            )

        outside = Finding(
            category=Category.CVC, granularity=Granularity.SYLLABLE,
            status=AnalysisStatus.SUPPORTED, rationale="invalid bounds fixture",
            span=Span(2, 4), matched_text="at",
        )
        with self.assertRaisesRegex(ValueError, "exceeds original_word"):
            WordAnalysis(
                original_word="cat", normalized_word="cat", status=WordStatus.ANALYZED,
                categories=(CategoryResult(Category.CVC, AnalysisStatus.SUPPORTED, (outside,)),),
            )

    def test_invalid_input_model_status_must_match_original_word_validity(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid original_word"):
            WordAnalysis(
                original_word="cat", normalized_word="", status=WordStatus.INVALID_INPUT,
                categories=(),
            )

        invalid = WordAnalysis(
            original_word="two words", normalized_word="", status=WordStatus.INVALID_INPUT,
            categories=(),
        )
        self.assertEqual(invalid.status, WordStatus.INVALID_INPUT)

    def test_public_model_rejects_matched_text_that_disagrees_with_span(self) -> None:
        finding = Finding(
            category=Category.CVC, granularity=Granularity.SYLLABLE,
            status=AnalysisStatus.SUPPORTED, rationale="invalid text fixture",
            span=Span(0, 1), matched_text="x",
        )

        with self.assertRaisesRegex(ValueError, "does not match"):
            WordAnalysis(
                original_word="cat", normalized_word="cat", status=WordStatus.ANALYZED,
                categories=(CategoryResult(Category.CVC, AnalysisStatus.SUPPORTED, (finding,)),),
            )

    def test_finding_details_are_defensively_copied_and_immutable(self) -> None:
        source = {"phonemes": "K AE T"}
        finding = Finding(
            category=Category.CVC, granularity=Granularity.SYLLABLE,
            status=AnalysisStatus.SUPPORTED, rationale="immutable details fixture",
            details=source,
        )

        source["phonemes"] = "changed"
        self.assertEqual(finding.details["phonemes"], "K AE T")
        with self.assertRaises(TypeError):
            finding.details["phonemes"] = "changed"  # type: ignore[index]

        copied = asdict(finding)
        self.assertEqual(copied["details"], {"phonemes": "K AE T"})


if __name__ == "__main__":
    unittest.main()
