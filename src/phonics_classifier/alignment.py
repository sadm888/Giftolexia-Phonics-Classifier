"""Public explicit-rule grapheme/phoneme alignment tools.

This module provides an algorithm only. Callers supply a pronunciation and
phoneset-compatible rules; no default pronunciation or spelling rules are
included. Use :func:`normalize_word` to retain original-character offsets.
"""

from ._alignment import AlignmentRule, AlignmentSearchResult, align_with_rules
from ._input import NormalizedWord, normalize_word

__all__ = [
    "AlignmentRule",
    "AlignmentSearchResult",
    "NormalizedWord",
    "align_with_rules",
    "normalize_word",
]
