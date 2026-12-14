from __future__ import annotations

import unittest

from phonics_classifier import Span, normalize_word
from phonics_classifier._patterns import PatternFamily, PatternRule, scan_patterns


class PatternScanningTests(unittest.TestCase):
    def test_scanner_preserves_repeated_and_overlapping_candidates(self) -> None:
        word = normalize_word("ababa")
        rules = (
            PatternRule("long", "aba", PatternFamily.VOWEL_GRAPHEME, "test-only rule"),
            PatternRule("short", "ba", PatternFamily.CONSONANT_BLEND, "test-only rule"),
        )

        candidates = scan_patterns(word, rules)

        self.assertEqual(
            tuple((item.rule_id, item.original_span) for item in candidates),
            (
                ("long", Span(0, 3)),
                ("short", Span(1, 3)),
                ("long", Span(2, 5)),
                ("short", Span(3, 5)),
            ),
        )

    def test_casefold_expanded_candidate_maps_to_one_original_character(self) -> None:
        word = normalize_word("aßb")
        rule = PatternRule("double-s", "ss", PatternFamily.VOWEL_GRAPHEME, "test-only rule")

        candidates = scan_patterns(word, (rule,))

        self.assertEqual(word.text, "assb")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].normalized_span, Span(1, 3))
        self.assertEqual(candidates[0].original_span, Span(1, 2))


if __name__ == "__main__":
    unittest.main()
