from __future__ import annotations

import unittest

from phonics_classifier import (
    AlignmentLink,
    AnalysisConfig,
    AnalysisProviders,
    AnalysisStatus,
    Category,
    CompoundCandidate,
    CompoundComponent,
    InflectionCandidate,
    LexicalEntry,
    PhonemeFeature,
    GraphemePhonemeAlignment,
    PhonemeKind,
    PhonemeSpan,
    Pronunciation,
    PronunciationPatternCandidate,
    SilentEPatternCandidate,
    SilentERelation,
    Syllabification,
    SyllabificationMethod,
    Span,
    analyze_word,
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
    ProviderError,
)


class _FixtureAlignmentProvider:
    provider_id = "detector-test-alignments"

    def __init__(self, alignments_by_word: dict[str, tuple[AlignmentLink, ...]]) -> None:
        self.alignments_by_word = alignments_by_word

    def align(self, word: str, pronunciation: Pronunciation):
        return (GraphemePhonemeAlignment(
            word=word,
            pronunciation_variant=pronunciation.variant_id,
            links=self.alignments_by_word[word.casefold()],
            source="detector-test-alignment",
        ),)


class _UnavailablePronunciationProvider:
    provider_id = "synthetic-failing-pronunciation"

    def pronunciations(self, word: str, *, profile: str | None = None):
        raise ProviderError("synthetic provider outage")


def _pronunciation(word: str, phones: tuple[str, ...], kinds: tuple[PhonemeKind, ...]) -> Pronunciation:
    return Pronunciation(
        word=word,
        phonemes=phones,
        profile="synthetic-test-profile",
        variant_id="synthetic-v1",
        source="synthetic-test-pronunciation",
        syllabification=Syllabification(
            syllables=(PhonemeSpan(0, len(phones)),),
            method=SyllabificationMethod.PRONUNCIATION_LEXICON,
            source="synthetic-test-syllables",
        ),
        phoneme_kinds=kinds,
    )


class DetectorIntegrationTests(unittest.TestCase):
    def test_overlapping_labels_are_returned_for_one_pronunciation(self) -> None:
        pronunciation = _pronunciation(
            "ship", ("SH", "IH", "P"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT),
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"ship": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"ship": (
                AlignmentLink(Span(0, 2), PhonemeSpan(0, 1), "digraph", "test"),
                AlignmentLink(Span(2, 3), PhonemeSpan(1, 2), "vowel", "test"),
                AlignmentLink(Span(3, 4), PhonemeSpan(2, 3), "final consonant", "test"),
            )}),
        )

        result = analyze_word("ship", providers=providers)
        by_category = {category.category: category for category in result.categories}

        self.assertEqual(by_category[Category.CONSONANT_DIGRAPH].status, AnalysisStatus.SUPPORTED)
        self.assertEqual(by_category[Category.CONSONANT_DIGRAPH].findings[0].span, Span(0, 2))
        self.assertEqual(by_category[Category.CVC].status, AnalysisStatus.SUPPORTED)
        self.assertEqual(by_category[Category.CLOSED_SYLLABLE].status, AnalysisStatus.SUPPORTED)

    def test_nested_digraph_inside_trigraph_is_not_confirmed(self) -> None:
        pronunciation = _pronunciation(
            "match", ("M", "AE", "CH"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT),
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"match": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"match": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "m", "test"),
                AlignmentLink(Span(1, 2), PhonemeSpan(1, 2), "a", "test"),
                AlignmentLink(Span(2, 5), PhonemeSpan(2, 3), "tch as one unit", "test"),
            )}),
        )

        result = analyze_word("match", providers=providers)
        digraph = next(item for item in result.categories if item.category is Category.CONSONANT_DIGRAPH)

        self.assertEqual(digraph.status, AnalysisStatus.NOT_FOUND)
        self.assertEqual(digraph.findings, ())

    def test_closed_compound_requires_a_matching_provider_decomposition(self) -> None:
        candidate = CompoundCandidate(
            word="sunflower",
            components=(
                CompoundComponent("sun", Span(0, 3)),
                CompoundComponent("flower", Span(3, 9)),
            ),
            source="synthetic-test-compound",
            rationale="synthetic component fixture",
        )
        provider = InMemoryCompoundProvider({"sunflower": (candidate,)})

        with_provider = analyze_word("sunflower", providers=AnalysisProviders(compounds=provider))
        without_provider = analyze_word("sunflower")
        supported = next(
            item for item in with_provider.categories if item.category is Category.COMPOUND_WORD
        )
        unavailable = next(
            item for item in without_provider.categories if item.category is Category.COMPOUND_WORD
        )

        self.assertEqual(supported.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(supported.findings[0].matched_text, "sunflower")
        self.assertEqual(unavailable.status, AnalysisStatus.UNAVAILABLE)

    def test_vowel_team_can_overlap_with_explicitly_silent_letters(self) -> None:
        pronunciation = _pronunciation("igh", ("AY",), (PhonemeKind.VOWEL,))
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"igh": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"igh": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "vowel", "test"),
                AlignmentLink(Span(1, 2), None, "silent spelling", "test"),
                AlignmentLink(Span(2, 3), None, "silent spelling", "test"),
            )}),
        )

        result = analyze_word("igh", providers=providers)
        by_category = {category.category: category for category in result.categories}

        self.assertEqual(by_category[Category.VOWEL_TEAM].status, AnalysisStatus.SUPPORTED)
        self.assertEqual(by_category[Category.VOWEL_TEAM].findings[0].matched_text, "igh")
        silent = by_category[Category.SILENT_LETTER]
        self.assertEqual(silent.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(tuple(finding.matched_text for finding in silent.findings), ("g", "h"))

    def test_blend_requires_separate_consonants_within_one_syllable(self) -> None:
        pronunciation = _pronunciation(
            "hand", ("H", "AE", "N", "D"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL,
             PhonemeKind.CONSONANT, PhonemeKind.CONSONANT),
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"hand": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"hand": tuple(
                AlignmentLink(Span(index, index + 1), PhonemeSpan(index, index + 1), "phone", "test")
                for index in range(4)
            )}),
        )

        result = analyze_word("hand", providers=providers)
        blend = next(item for item in result.categories if item.category is Category.CONSONANT_BLEND)

        self.assertEqual(blend.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(blend.findings[0].matched_text, "nd")
        self.assertEqual(blend.findings[0].details["phonemes"], "N D")
        cvcc = next(item for item in result.categories if item.category is Category.CVCC)
        self.assertEqual(cvcc.status, AnalysisStatus.SUPPORTED)

    def test_silent_e_requires_provider_relation_and_matching_alignment(self) -> None:
        pronunciation = _pronunciation(
            "make", ("M", "EY", "K"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT),
        )
        relation = SilentEPatternCandidate(
            word="make", vowel_span=Span(1, 2), consonant_span=Span(2, 3),
            silent_e_span=Span(3, 4), pronunciation_variant="synthetic-v1",
            relation=SilentERelation.LONG_VOWEL, source="synthetic-test-relation",
            rationale="synthetic relation fixture",
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"make": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"make": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "m", "test"),
                AlignmentLink(Span(1, 2), PhonemeSpan(1, 2), "vowel", "test"),
                AlignmentLink(Span(2, 3), PhonemeSpan(2, 3), "k", "test"),
                AlignmentLink(Span(3, 4), None, "silent e", "test"),
            )}),
            silent_e=InMemorySilentEProvider({"make": (relation,)}),
        )

        result = analyze_word("make", providers=providers)
        silent_e = next(item for item in result.categories if item.category is Category.SILENT_E)

        self.assertEqual(silent_e.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(silent_e.findings[0].matched_text, "ake")

    def test_r_controlled_pattern_is_variant_and_alignment_bound(self) -> None:
        pronunciation = _pronunciation(
            "bird", ("B", "ER", "D"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT),
        )
        pattern = PronunciationPatternCandidate(
            category=Category.R_CONTROLLED_VOWEL, word="bird",
            grapheme_span=Span(1, 3), phoneme_span=PhonemeSpan(1, 2),
            pronunciation_variant="synthetic-v1", syllable_index=0,
            source="synthetic-test-pattern", rationale="synthetic r-control fixture",
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"bird": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"bird": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "b", "test"),
                AlignmentLink(Span(1, 3), PhonemeSpan(1, 2), "ir", "test"),
                AlignmentLink(Span(3, 4), PhonemeSpan(2, 3), "d", "test"),
            )}),
            r_controlled=InMemoryRControlledProvider({"bird": (pattern,)}),
        )

        result = analyze_word("bird", providers=providers)
        finding = next(item for item in result.categories if item.category is Category.R_CONTROLLED_VOWEL)

        self.assertEqual(finding.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(finding.findings[0].span, Span(1, 3))

    def test_multisyllabic_and_open_syllable_findings_require_reviewed_method(self) -> None:
        pronunciation = Pronunciation(
            word="paper", phonemes=("P", "EY", "P", "ER"),
            profile="synthetic-test-profile", variant_id="synthetic-v1",
            source="synthetic-test-pronunciation",
            syllabification=Syllabification(
                syllables=(PhonemeSpan(0, 2), PhonemeSpan(2, 4)),
                method=SyllabificationMethod.PRONUNCIATION_LEXICON,
                source="synthetic-test-syllables",
            ),
            phoneme_kinds=(
                PhonemeKind.CONSONANT, PhonemeKind.VOWEL,
                PhonemeKind.CONSONANT, PhonemeKind.VOWEL,
            ),
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"paper": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"paper": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "p", "test"),
                AlignmentLink(Span(1, 2), PhonemeSpan(1, 2), "first vowel", "test"),
                AlignmentLink(Span(2, 3), PhonemeSpan(2, 3), "p", "test"),
                AlignmentLink(Span(3, 5), PhonemeSpan(3, 4), "final vowel", "test"),
            )}),
        )

        result = analyze_word("paper", providers=providers)
        by_category = {item.category: item for item in result.categories}

        self.assertEqual(by_category[Category.MULTISYLLABIC_WORD].status, AnalysisStatus.SUPPORTED)
        self.assertEqual(by_category[Category.OPEN_SYLLABLE].status, AnalysisStatus.SUPPORTED)

        heuristic_pronunciation = Pronunciation(
            word=pronunciation.word, phonemes=pronunciation.phonemes,
            profile=pronunciation.profile, variant_id="heuristic-v1",
            source=pronunciation.source,
            syllabification=Syllabification(
                syllables=pronunciation.syllabification.syllables,
                method=SyllabificationMethod.HEURISTIC,
                source="synthetic-heuristic-syllables",
            ),
            phoneme_kinds=pronunciation.phoneme_kinds,
        )
        heuristic_result = analyze_word("paper", providers=AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"paper": (heuristic_pronunciation,)}),
            alignment=providers.alignment,
        ))
        heuristic_multi = next(
            item for item in heuristic_result.categories
            if item.category is Category.MULTISYLLABIC_WORD
        )
        self.assertNotEqual(heuristic_multi.status, AnalysisStatus.SUPPORTED)

    def test_consonant_le_uses_lateral_phone_and_explicit_silent_final_e(self) -> None:
        pronunciation = Pronunciation(
            word="table", phonemes=("T", "AE", "B", "L"),
            profile="synthetic-test-profile", variant_id="synthetic-v1",
            source="synthetic-test-pronunciation",
            syllabification=Syllabification(
                syllables=(PhonemeSpan(0, 2), PhonemeSpan(2, 4)),
                method=SyllabificationMethod.PRONUNCIATION_LEXICON,
                source="synthetic-test-syllables",
            ),
            phoneme_kinds=(
                PhonemeKind.CONSONANT, PhonemeKind.VOWEL,
                PhonemeKind.CONSONANT, PhonemeKind.CONSONANT,
            ),
            phoneme_features=(
                frozenset(), frozenset(), frozenset(), frozenset({PhonemeFeature.LATERAL}),
            ),
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({"table": (pronunciation,)}),
            alignment=_FixtureAlignmentProvider({"table": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "t", "test"),
                AlignmentLink(Span(1, 2), PhonemeSpan(1, 2), "a", "test"),
                AlignmentLink(Span(2, 3), PhonemeSpan(2, 3), "b", "test"),
                AlignmentLink(Span(3, 4), PhonemeSpan(3, 4), "l", "test"),
                AlignmentLink(Span(4, 5), None, "silent e", "test"),
            )}),
        )

        result = analyze_word("table", providers=providers)
        consonant_le = next(
            item for item in result.categories if item.category is Category.CONSONANT_LE_SYLLABLE
        )

        self.assertEqual(consonant_le.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(consonant_le.findings[0].matched_text, "ble")

    def test_irregularity_requires_lexical_evidence_and_a_validated_pattern(self) -> None:
        pronunciation = _pronunciation(
            "bird", ("B", "ER", "D"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT),
        )
        irregularity = PronunciationPatternCandidate(
            category=Category.IRREGULAR_WORD, word="bird",
            grapheme_span=Span(1, 2), phoneme_span=PhonemeSpan(1, 2),
            pronunciation_variant="synthetic-v1", syllable_index=None,
            source="synthetic-test-irregularity", rationale="synthetic exception fixture",
            rule_inventory_id="fixture-rules-v1",
        )
        common = {
            "pronunciation": InMemoryPronunciationProvider({"bird": (pronunciation,)}),
            "alignment": _FixtureAlignmentProvider({"bird": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "b", "test"),
                AlignmentLink(Span(1, 2), PhonemeSpan(1, 2), "i", "test"),
                AlignmentLink(Span(2, 3), PhonemeSpan(1, 2), "r", "test"),
                AlignmentLink(Span(3, 4), PhonemeSpan(2, 3), "d", "test"),
            )}),
            "irregularity": InMemoryIrregularityProvider({"bird": (irregularity,)}),
        }

        without_lexicon = analyze_word("bird", providers=AnalysisProviders(**common))
        with_lexicon = analyze_word("bird", providers=AnalysisProviders(
            **common,
            lexical=InMemoryLexicalProvider({"bird": LexicalEntry("bird", "synthetic-test-lexicon")}),
        ))
        unsupported = next(item for item in without_lexicon.categories if item.category is Category.IRREGULAR_WORD)
        supported = next(item for item in with_lexicon.categories if item.category is Category.IRREGULAR_WORD)

        self.assertEqual(unsupported.status, AnalysisStatus.UNAVAILABLE)
        self.assertEqual(supported.status, AnalysisStatus.SUPPORTED)

    def test_inflectional_substrings_are_not_inferred_without_provider_record(self) -> None:
        morphology = InMemoryMorphologyProvider({"king": ()})

        result = analyze_word("king", providers=AnalysisProviders(morphology=morphology))
        ending = next(item for item in result.categories if item.category is Category.INFLECTIONAL_ENDING)

        self.assertEqual(ending.status, AnalysisStatus.NOT_FOUND)
        self.assertEqual(ending.findings, ())

    def test_attested_inflection_preserves_exact_suffix_span(self) -> None:
        candidate = InflectionCandidate(
            word="Jumped", base="jump", suffix="ed", inflection="past",
            base_span=Span(0, 4), suffix_span=Span(4, 6),
            source="synthetic-test-morphology", rationale="synthetic past-tense fixture",
        )
        provider = InMemoryMorphologyProvider({"Jumped": (candidate,)})

        result = analyze_word("Jumped", providers=AnalysisProviders(morphology=provider))
        ending = next(item for item in result.categories if item.category is Category.INFLECTIONAL_ENDING)

        self.assertEqual(ending.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(ending.findings[0].span, Span(4, 6))
        self.assertEqual(ending.findings[0].matched_text, "ed")

    def test_pronunciation_pattern_results_remain_variant_specific(self) -> None:
        pronunciation_a = Pronunciation(
            word="toy", phonemes=("T", "OY"), profile="profile-a",
            variant_id="profile-a-v1", source="synthetic-profile-a",
            syllabification=Syllabification(
                syllables=(PhonemeSpan(0, 2),),
                method=SyllabificationMethod.PRONUNCIATION_LEXICON,
                source="synthetic-syllables-a",
            ),
            phoneme_kinds=(PhonemeKind.CONSONANT, PhonemeKind.VOWEL),
        )
        pronunciation_b = Pronunciation(
            word="toy", phonemes=("T", "OY"), profile="profile-b",
            variant_id="profile-b-v1", source="synthetic-profile-b",
            syllabification=pronunciation_a.syllabification,
            phoneme_kinds=pronunciation_a.phoneme_kinds,
        )
        pattern = PronunciationPatternCandidate(
            category=Category.DIPHTHONG, word="toy", grapheme_span=Span(1, 3),
            phoneme_span=PhonemeSpan(1, 2), pronunciation_variant="profile-a-v1",
            syllable_index=0, source="synthetic-test-diphthong",
            rationale="synthetic variant-specific fixture",
        )
        providers = AnalysisProviders(
            pronunciation=InMemoryPronunciationProvider({
                "toy": (pronunciation_a, pronunciation_b),
            }),
            alignment=_FixtureAlignmentProvider({"toy": (
                AlignmentLink(Span(0, 1), PhonemeSpan(0, 1), "t", "test"),
                AlignmentLink(Span(1, 3), PhonemeSpan(1, 2), "oy", "test"),
            )}),
            diphthongs=InMemoryDiphthongProvider({"toy": (pattern,)}),
        )

        all_variants = analyze_word("toy", providers=providers)
        selected_variant = analyze_word(
            "toy", config=AnalysisConfig(pronunciation_profile="profile-b"),
            providers=providers,
        )
        all_findings = next(item for item in all_variants.categories if item.category is Category.DIPHTHONG)
        selected_findings = next(item for item in selected_variant.categories if item.category is Category.DIPHTHONG)

        self.assertEqual(all_findings.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(all_findings.findings[0].pronunciation_variant, "profile-a-v1")
        self.assertEqual(selected_findings.status, AnalysisStatus.NOT_FOUND)

    def test_duplicate_pronunciation_variant_ids_remain_uncertain(self) -> None:
        pronunciation = _pronunciation(
            "ship", ("SH", "IH", "P"),
            (PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT),
        )
        duplicate = Pronunciation(
            word=pronunciation.word, phonemes=pronunciation.phonemes,
            profile="another-synthetic-profile", variant_id=pronunciation.variant_id,
            source="another-synthetic-source", syllabification=pronunciation.syllabification,
            phoneme_kinds=pronunciation.phoneme_kinds,
        )

        class DuplicateVariantProvider:
            provider_id = "duplicate-variant-test-provider"

            def pronunciations(self, word: str, *, profile: str | None = None):
                return (pronunciation, duplicate)

        providers = AnalysisProviders(
            pronunciation=DuplicateVariantProvider(),
            alignment=_FixtureAlignmentProvider({"ship": (
                AlignmentLink(Span(0, 2), PhonemeSpan(0, 1), "digraph", "test"),
                AlignmentLink(Span(2, 3), PhonemeSpan(1, 2), "vowel", "test"),
                AlignmentLink(Span(3, 4), PhonemeSpan(2, 3), "final consonant", "test"),
            )}),
        )

        result = analyze_word("ship", providers=providers)
        digraph = next(item for item in result.categories if item.category is Category.CONSONANT_DIGRAPH)

        self.assertEqual(digraph.status, AnalysisStatus.UNCERTAIN)
        self.assertEqual(digraph.findings, ())

    def test_supported_compound_survives_an_unavailable_pronunciation_provider(self) -> None:
        candidate = CompoundCandidate(
            word="sunflower",
            components=(CompoundComponent("sun", Span(0, 3)), CompoundComponent("flower", Span(3, 9))),
            source="synthetic-test-compound", rationale="synthetic decomposition",
        )
        result = analyze_word("sunflower", providers=AnalysisProviders(
            pronunciation=_UnavailablePronunciationProvider(),
            compounds=InMemoryCompoundProvider({"sunflower": (candidate,)}),
        ))
        by_category = {item.category: item for item in result.categories}

        self.assertEqual(by_category[Category.COMPOUND_WORD].status, AnalysisStatus.SUPPORTED)
        self.assertEqual(by_category[Category.CVC].status, AnalysisStatus.UNAVAILABLE)
        self.assertTrue(any("synthetic provider outage" in item for item in result.diagnostics))

    def test_facade_not_found_filter_keeps_unresolved_categories(self) -> None:
        result = analyze_word("ship", config=AnalysisConfig(include_not_found=False))

        self.assertTrue(result.categories)
        self.assertTrue(all(item.status is not AnalysisStatus.NOT_FOUND for item in result.categories))
        self.assertTrue(any(item.status is AnalysisStatus.UNAVAILABLE for item in result.categories))


if __name__ == "__main__":
    unittest.main()
