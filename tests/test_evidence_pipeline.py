from __future__ import annotations

import unittest

from phonics_classifier import (
    AlignmentLink,
    AnalysisProviders,
    GraphemePhonemeAlignment,
    InflectionCandidate,
    LexicalEntry,
    PhonemeSpan,
    Pronunciation,
    Span,
)
from phonics_classifier._pipeline import EvidenceState, collect_word_evidence
from phonics_classifier.providers import ProviderError


class _Pronunciations:
    provider_id = "test-pronunciations"

    def __init__(self, value: object | None = None, error: Exception | None = None) -> None:
        self.value = value or Pronunciation(
            word="jumped", phonemes=("JH",), profile="test-profile",
            variant_id="test-v1", source="test-fixture",
        )
        self.error = error
        self.calls: list[tuple[str, str | None]] = []

    def pronunciations(self, word: str, *, profile: str | None = None):
        self.calls.append((word, profile))
        if self.error is not None:
            raise self.error
        return (self.value,)


class _Alignments:
    provider_id = "test-alignments"

    def __init__(self, *, wrong_word: bool = False) -> None:
        self.wrong_word = wrong_word
        self.calls: list[tuple[str, Pronunciation]] = []

    def align(self, word: str, pronunciation: Pronunciation):
        self.calls.append((word, pronunciation))
        return (GraphemePhonemeAlignment(
            word="other" if self.wrong_word else word,
            pronunciation_variant=pronunciation.variant_id,
            links=(AlignmentLink(
                grapheme_span=Span(0, len(word)),
                phoneme_span=PhonemeSpan(0, 1),
                rationale="test fixture mapping",
                source="test-fixture",
            ),),
            source="test-fixture",
        ),
        )


class _Lexicon:
    provider_id = "test-lexicon"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def lookup(self, word: str):
        self.calls.append(word)
        return LexicalEntry(word=word, source="test-fixture")


class _Morphology:
    provider_id = "test-morphology"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def inflections(self, word: str):
        self.calls.append(word)
        return (InflectionCandidate(
            word=word, base="jump", suffix="ed", inflection="past",
            base_span=Span(0, 4), suffix_span=Span(4, 6),
            source="test-fixture", rationale="test fixture morphology",
        ),)


class EvidencePipelineTests(unittest.TestCase):
    def test_provider_calls_preserve_lookup_and_span_coordinate_boundaries(self) -> None:
        pronunciations = _Pronunciations()
        alignments = _Alignments()
        lexicon = _Lexicon()
        morphology = _Morphology()
        providers = AnalysisProviders(
            pronunciation=pronunciations, alignment=alignments,
            lexical=lexicon, morphology=morphology,
        )

        evidence = collect_word_evidence("Jumped", providers, profile="test-profile")

        self.assertEqual(pronunciations.calls, [("jumped", "test-profile")])
        self.assertEqual(alignments.calls[0][0], "Jumped")
        self.assertEqual(lexicon.calls, ["jumped"])
        self.assertEqual(morphology.calls, ["Jumped"])
        self.assertEqual(evidence.alignments.state, EvidenceState.RETURNED)
        self.assertEqual(evidence.inflections.items[0].suffix_span, Span(4, 6))

    def test_malformed_provider_evidence_is_failed_and_withheld(self) -> None:
        providers = AnalysisProviders(pronunciation=_Pronunciations(value=object()))

        evidence = collect_word_evidence("jumped", providers)

        self.assertEqual(evidence.pronunciations.state, EvidenceState.FAILED)
        self.assertEqual(evidence.pronunciations.items, ())
        self.assertEqual(evidence.alignments.state, EvidenceState.UNCONFIGURED)

    def test_documented_provider_error_is_recorded_without_becoming_no_entry(self) -> None:
        provider = _Pronunciations(error=ProviderError("source unavailable"))

        evidence = collect_word_evidence("jumped", AnalysisProviders(pronunciation=provider))

        self.assertEqual(evidence.pronunciations.state, EvidenceState.FAILED)
        self.assertEqual(evidence.pronunciations.error, "source unavailable")

    def test_invalid_alignment_ownership_is_rejected(self) -> None:
        alignments = _Alignments(wrong_word=True)
        evidence = collect_word_evidence(
            "jumped", AnalysisProviders(
                pronunciation=_Pronunciations(), alignment=alignments,
            ),
        )

        self.assertEqual(evidence.alignments.state, EvidenceState.FAILED)
        self.assertEqual(evidence.alignments.items, ())

    def test_unexpected_provider_exceptions_remain_visible(self) -> None:
        class BuggyPronunciations(_Pronunciations):
            def pronunciations(self, word: str, *, profile: str | None = None):
                raise RuntimeError("adapter bug")

        with self.assertRaisesRegex(RuntimeError, "adapter bug"):
            collect_word_evidence("jumped", AnalysisProviders(pronunciation=BuggyPronunciations()))


if __name__ == "__main__":
    unittest.main()
