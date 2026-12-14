from __future__ import annotations

import unittest

from phonics_classifier import PhonemeSpan, Pronunciation, Span
from phonics_classifier.alignment import (
    AlignmentRule,
    align_with_rules,
    normalize_word,
)


def _rule(rule_id: str, grapheme: str, phones: tuple[str, ...]) -> AlignmentRule:
    return AlignmentRule(
        rule_id=rule_id,
        grapheme=grapheme,
        phonemes=phones,
        source="alignment-test-fixture",
        rationale=f"fixture {rule_id}",
    )


def _pronunciation(word: str, phones: tuple[str, ...]) -> Pronunciation:
    return Pronunciation(
        word=word.casefold(),
        phonemes=phones,
        profile="fixture-profile",
        variant_id="fixture-v1",
        source="alignment-test-fixture",
    )


class ExplicitAlignmentTests(unittest.TestCase):
    def test_alignment_maps_casefolded_search_back_to_original_spelling(self) -> None:
        word = normalize_word("Ship")
        pronunciation = _pronunciation("Ship", ("SH", "IH", "P"))
        rules = (
            _rule("sh", "sh", ("SH",)),
            _rule("i", "i", ("IH",)),
            _rule("p", "p", ("P",)),
        )

        result = align_with_rules(word, pronunciation, rules)

        self.assertFalse(result.truncated)
        self.assertEqual(len(result.alignments), 1)
        alignment = result.alignments[0]
        self.assertEqual(alignment.word, "Ship")
        self.assertEqual(
            tuple(link.grapheme_span for link in alignment.links),
            (Span(0, 2), Span(2, 3), Span(3, 4)),
        )
        self.assertEqual(
            tuple(link.phoneme_span for link in alignment.links),
            (PhonemeSpan(0, 1), PhonemeSpan(1, 2), PhonemeSpan(2, 3)),
        )

    def test_search_preserves_ambiguity_and_reports_real_truncation(self) -> None:
        word = normalize_word("aa")
        pronunciation = _pronunciation("aa", ("A", "A"))
        rules = (_rule("a", "a", ("A",)), _rule("aa", "aa", ("A", "A")))

        complete = align_with_rules(word, pronunciation, rules)
        limited = align_with_rules(word, pronunciation, rules, max_alignments=1)

        self.assertEqual(len(complete.alignments), 2)
        self.assertFalse(complete.truncated)
        self.assertEqual(len(limited.alignments), 1)
        self.assertTrue(limited.truncated)

    def test_explicit_silent_rule_has_no_phoneme_span(self) -> None:
        word = normalize_word("make")
        pronunciation = _pronunciation("make", ("M", "A", "K"))
        rules = (
            _rule("m", "m", ("M",)), _rule("a", "a", ("A",)),
            _rule("k", "k", ("K",)), _rule("silent-e", "e", ()),
        )

        result = align_with_rules(word, pronunciation, rules)

        self.assertEqual(len(result.alignments), 1)
        self.assertIsNone(result.alignments[0].links[-1].phoneme_span)
        self.assertEqual(result.alignments[0].links[-1].grapheme_span, Span(3, 4))

    def test_incomplete_rules_do_not_return_partial_alignments(self) -> None:
        result = align_with_rules(
            normalize_word("cat"),
            _pronunciation("cat", ("K", "AE", "T")),
            (_rule("c", "c", ("K",)), _rule("a", "a", ("AE",))),
        )

        self.assertEqual(result.alignments, ())
        self.assertFalse(result.truncated)

    def test_alignment_rejects_mismatched_words_and_invalid_caps(self) -> None:
        word = normalize_word("cat")
        pronunciation = _pronunciation("dog", ("D", "AO", "G"))

        with self.assertRaises(ValueError):
            align_with_rules(word, pronunciation, ())
        with self.assertRaises(TypeError):
            align_with_rules(word, _pronunciation("cat", ("K",)), (), max_alignments=True)
        with self.assertRaises(ValueError):
            align_with_rules(word, _pronunciation("cat", ("K",)), (), max_alignments=0)


if __name__ == "__main__":
    unittest.main()
