from __future__ import annotations

import unittest

from phonics_classifier import (
    AnalysisProviders,
    Category,
    CompoundCandidate,
    CompoundComponent,
    InflectionCandidate,
    LexicalEntry,
    PhonemeSpan,
    Pronunciation,
    PronunciationPatternCandidate,
    SilentEPatternCandidate,
    SilentERelation,
    Span,
)
from phonics_classifier.providers import (
    InMemoryCompoundProvider,
    InMemoryDiphthongProvider,
    InMemoryIrregularityProvider,
    InMemoryLexicalProvider,
    InMemoryMorphologyProvider,
    InMemoryPronunciationProvider,
    InMemoryRControlledProvider,
    InMemorySilentEProvider,
)


def _pronunciation(variant: str = "v1", profile: str = "sample") -> Pronunciation:
    return Pronunciation(
        word="bird", phonemes=("B", "ER", "D"), profile=profile,
        variant_id=variant, source="test-fixture",
    )


def _pattern(category: Category, variant: str, word: str = "bird") -> PronunciationPatternCandidate:
    syllable_index = None if category is Category.IRREGULAR_WORD else 0
    return PronunciationPatternCandidate(
        category=category, word=word, grapheme_span=Span(1, 3),
        phoneme_span=PhonemeSpan(1, 2), pronunciation_variant=variant,
        syllable_index=syllable_index, source="test-fixture", rationale="fixture evidence",
        rule_inventory_id="regular-v1" if category is Category.IRREGULAR_WORD else None,
    )


class InMemoryProviderTests(unittest.TestCase):
    def test_pronunciation_provider_preserves_variants_and_filters_explicit_profile(self) -> None:
        us = _pronunciation("us-v1", "profile-us")
        other = _pronunciation("other-v1", "profile-other")
        provider = InMemoryPronunciationProvider({"BIRD": (us, other)})

        self.assertEqual(provider.pronunciations("bird"), (us, other))
        self.assertEqual(provider.pronunciations("BIRD", profile="profile-us"), (us,))
        self.assertEqual(provider.pronunciations("bird", profile="missing"), ())

    def test_pronunciation_provider_rejects_duplicate_casefolded_keys(self) -> None:
        with self.assertRaises(ValueError):
            InMemoryPronunciationProvider({"Bird": (), "bird": ()})

    def test_lexical_provider_casefolds_and_returns_none_for_miss(self) -> None:
        provider = InMemoryLexicalProvider({
            "bird": LexicalEntry(word="bird", source="test-fixture"),
        })

        self.assertEqual(provider.lookup("BIRD").word, "bird")
        self.assertIsNone(provider.lookup("unlisted"))

    def test_span_bearing_providers_use_exact_original_spelling(self) -> None:
        inflection = InflectionCandidate(
            word="jumped", base="jump", suffix="ed", inflection="past",
            base_span=Span(0, 4), suffix_span=Span(4, 6),
            source="test-fixture", rationale="fixture evidence",
        )
        compound = CompoundCandidate(
            word="sunflower",
            components=(CompoundComponent("sun", Span(0, 3)), CompoundComponent("flower", Span(3, 9))),
            source="test-fixture", rationale="fixture evidence",
        )

        morphology = InMemoryMorphologyProvider({"jumped": (inflection,)})
        compounds = InMemoryCompoundProvider({"sunflower": (compound,)})
        self.assertEqual(morphology.inflections("jumped"), (inflection,))
        self.assertEqual(morphology.inflections("Jumped"), ())
        self.assertEqual(compounds.compounds("sunflower"), (compound,))
        self.assertEqual(compounds.compounds("Sunflower"), ())

    def test_silent_e_provider_filters_by_variant(self) -> None:
        candidate = SilentEPatternCandidate(
            word="make", vowel_span=Span(1, 2), consonant_span=Span(2, 3),
            silent_e_span=Span(3, 4), pronunciation_variant="v1",
            relation=SilentERelation.LONG_VOWEL, source="test-fixture",
            rationale="fixture evidence",
        )
        provider = InMemorySilentEProvider({"make": (candidate,)})
        pronunciation = _pronunciation("v1")

        self.assertEqual(provider.patterns("make", pronunciation, None), (candidate,))
        self.assertEqual(provider.patterns("Make", pronunciation, None), ())

    def test_pronunciation_pattern_providers_filter_variants_and_require_lexical_entry(self) -> None:
        candidate = _pattern(Category.R_CONTROLLED_VOWEL, "v1")
        r_provider = InMemoryRControlledProvider({"bird": (candidate,)})
        pronunciation = _pronunciation("v1")

        self.assertEqual(r_provider.patterns("bird", pronunciation, None), (candidate,))
        self.assertEqual(r_provider.patterns("bird", _pronunciation("v2"), None), ())

        irregular = _pattern(Category.IRREGULAR_WORD, "v1")
        i_provider = InMemoryIrregularityProvider({"bird": (irregular,)})
        self.assertEqual(i_provider.irregularities("bird", pronunciation, None, None), ())
        entry = LexicalEntry(word="bird", source="test-fixture")
        self.assertEqual(i_provider.irregularities("bird", pronunciation, None, entry), (irregular,))

        diphthong = _pattern(Category.DIPHTHONG, "v1")
        d_provider = InMemoryDiphthongProvider({"bird": (diphthong,)})
        self.assertEqual(d_provider.patterns("bird", pronunciation, None), (diphthong,))

    def test_analysis_providers_fail_fast_for_missing_adapter_method(self) -> None:
        with self.assertRaisesRegex(TypeError, "pronunciations"):
            AnalysisProviders(pronunciation=object())  # type: ignore[arg-type]

    def test_in_memory_provider_ids_cannot_change_after_construction(self) -> None:
        providers = (
            InMemoryPronunciationProvider({}),
            InMemoryLexicalProvider({}),
            InMemoryMorphologyProvider({}),
            InMemoryCompoundProvider({}),
            InMemorySilentEProvider({}),
            InMemoryRControlledProvider({}),
            InMemoryDiphthongProvider({}),
            InMemoryIrregularityProvider({}),
        )
        for provider in providers:
            with self.subTest(provider=type(provider).__name__):
                with self.assertRaisesRegex(AttributeError, "configuration is immutable"):
                    provider.provider_id = "changed"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
