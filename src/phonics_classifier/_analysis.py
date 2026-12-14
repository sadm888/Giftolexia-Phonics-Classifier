"""Public analysis orchestration for one word or one assessment batch."""

from __future__ import annotations

from collections.abc import Iterable

from ._blends import detect_consonant_blends
from ._compounds import detect_compound_words
from ._digraphs import detect_consonant_digraphs
from ._inflections import detect_inflectional_endings
from ._pipeline import (
    AnalysisProviders,
    EvidenceState,
    WordEvidence,
    collect_word_evidence,
)
from ._pronunciation_patterns import resolve_pronunciation_patterns
from ._input import normalize_word
from ._evidence import PhonemeKind, Pronunciation, SyllabificationMethod
from ._patterns import PatternFamily
from ._silent_e import detect_silent_e_patterns
from ._silent_letters import detect_silent_letters
from ._syllable_categories import detect_syllable_categories
from ._syllable_shapes import detect_syllable_shapes
from ._statuses import (
    CategoryAssessment,
    EvidenceCoverage,
    build_category_results,
)
from ._vowel_teams import detect_vowel_teams
from .models import (
    AnalysisConfig,
    AnalysisStatus,
    AssessmentAnalysis,
    Category,
    Finding,
    Granularity,
    WordAnalysis,
    WordStatus,
)


def _provider_alignment_coverage(evidence: WordEvidence) -> EvidenceCoverage:
    """Check whether each returned pronunciation has a usable alignment."""

    if (
        evidence.pronunciations.state is not EvidenceState.RETURNED
        or evidence.alignments.state is EvidenceState.FAILED
        or evidence.alignments.state is EvidenceState.UNCONFIGURED
        or not evidence.pronunciations.items
        or not evidence.alignments.items
    ):
        return EvidenceCoverage.UNAVAILABLE

    if evidence.alignments.state is EvidenceState.FAILED:
        return EvidenceCoverage.UNAVAILABLE

    variants: dict[str, list[Pronunciation]] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() != evidence.word.text:
            return EvidenceCoverage.INCOMPLETE
        variants.setdefault(pronunciation.variant_id, []).append(pronunciation)
    if any(len(items) != 1 for items in variants.values()):
        return EvidenceCoverage.INCOMPLETE

    if any(
        alignment.word.casefold() != evidence.word.text
        or alignment.pronunciation_variant not in variants
        for alignment in evidence.alignments.items
    ):
        return EvidenceCoverage.INCOMPLETE
    for variant_id, pronunciations in variants.items():
        pronunciation = pronunciations[0]
        paths = tuple(
            alignment for alignment in evidence.alignments.items
            if alignment.pronunciation_variant == variant_id
        )
        if not paths:
            return EvidenceCoverage.INCOMPLETE
        for alignment in paths:
            grapheme_positions: set[int] = set()
            phoneme_indices: set[int] = set()
            for link in alignment.links:
                span = link.grapheme_span
                if span.end > len(evidence.word.original):
                    return EvidenceCoverage.INCOMPLETE
                grapheme_positions.update(range(span.start, span.end))
                phone_span = link.phoneme_span
                if phone_span is not None:
                    if (
                        phone_span.end <= phone_span.start
                        or phone_span.end > len(pronunciation.phonemes)
                    ):
                        return EvidenceCoverage.INCOMPLETE
                    phoneme_indices.update(range(phone_span.start, phone_span.end))
            if grapheme_positions != set(range(len(evidence.word.original))):
                return EvidenceCoverage.INCOMPLETE
            if phoneme_indices != set(range(len(pronunciation.phonemes))):
                return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _candidate_coverage(
    evidence: WordEvidence,
    *,
    has_candidates: bool,
    requires_phoneme_kinds: bool = False,
    requires_syllabification: bool = False,
) -> EvidenceCoverage:
    if not has_candidates:
        return EvidenceCoverage.COMPLETE
    alignment_coverage = _provider_alignment_coverage(evidence)
    if alignment_coverage is not EvidenceCoverage.COMPLETE:
        return alignment_coverage
    pronunciations = evidence.pronunciations.items
    if requires_phoneme_kinds and any(
        pronunciation.phoneme_kinds is None for pronunciation in pronunciations
    ):
        if all(pronunciation.phoneme_kinds is None for pronunciation in pronunciations):
            return EvidenceCoverage.UNAVAILABLE
        return EvidenceCoverage.INCOMPLETE
    if requires_syllabification:
        syllabifications = tuple(
            pronunciation.syllabification for pronunciation in pronunciations
        )
        if any(syllabification is None for syllabification in syllabifications):
            return EvidenceCoverage.UNAVAILABLE
        if any(
            syllabification.method is SyllabificationMethod.HEURISTIC
            for syllabification in syllabifications
            if syllabification is not None
        ):
            return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _syllable_shape_coverage(
    evidence: WordEvidence,
    category: Category,
    findings: tuple[Finding, ...],
) -> EvidenceCoverage:
    """Require classified phones, reliable syllables, and usable alignments."""

    if (
        evidence.pronunciations.state is not EvidenceState.RETURNED
        or not evidence.pronunciations.items
    ):
        return EvidenceCoverage.UNAVAILABLE
    alignment_coverage = _provider_alignment_coverage(evidence)
    if alignment_coverage is not EvidenceCoverage.COMPLETE:
        return alignment_coverage
    missing_kinds = tuple(
        pronunciation.phoneme_kinds is None
        for pronunciation in evidence.pronunciations.items
    )
    missing_syllables = tuple(
        pronunciation.syllabification is None
        for pronunciation in evidence.pronunciations.items
    )
    if any(missing_kinds) or any(missing_syllables):
        if all(missing_kinds) or all(missing_syllables):
            return EvidenceCoverage.UNAVAILABLE
        return EvidenceCoverage.INCOMPLETE
    if any(
        pronunciation.syllabification.method is SyllabificationMethod.HEURISTIC
        for pronunciation in evidence.pronunciations.items
        if pronunciation.syllabification is not None
    ):
        return EvidenceCoverage.INCOMPLETE
    # If phonemes establish a target shape but alignment cannot map its
    # syllable span, do not incorrectly resolve the category as not_found.
    for pronunciation in evidence.pronunciations.items:
        kinds = pronunciation.phoneme_kinds
        syllabification = pronunciation.syllabification
        if kinds is None or syllabification is None:
            continue
        for syllable_index, syllable in enumerate(syllabification.syllables):
            sequence = tuple(kinds[syllable.start:syllable.end])
            if category is Category.CVC:
                matches = sequence == (
                    PhonemeKind.CONSONANT, PhonemeKind.VOWEL, PhonemeKind.CONSONANT
                )
            elif category is Category.CVCC:
                matches = sequence == (
                    PhonemeKind.CONSONANT, PhonemeKind.VOWEL,
                    PhonemeKind.CONSONANT, PhonemeKind.CONSONANT,
                )
            elif category is Category.CLOSED_SYLLABLE:
                matches = (
                    PhonemeKind.VOWEL in sequence
                    and sequence[-1] is PhonemeKind.CONSONANT
                )
            elif category is Category.OPEN_SYLLABLE:
                matches = (
                    PhonemeKind.VOWEL in sequence
                    and sequence[-1] is PhonemeKind.VOWEL
                )
            else:
                matches = False
            if matches and not any(
                finding.pronunciation_variant == pronunciation.variant_id
                and finding.syllable_index == syllable_index
                for finding in findings
            ):
                return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _syllabification_coverage(evidence: WordEvidence) -> EvidenceCoverage:
    """Require reliable pronunciation-backed boundaries for word syllable count."""

    if (
        evidence.pronunciations.state is not EvidenceState.RETURNED
        or not evidence.pronunciations.items
    ):
        return EvidenceCoverage.UNAVAILABLE
    variants: dict[str, int] = {}
    for pronunciation in evidence.pronunciations.items:
        if pronunciation.word.casefold() != evidence.word.text:
            return EvidenceCoverage.INCOMPLETE
        variants[pronunciation.variant_id] = variants.get(pronunciation.variant_id, 0) + 1
    if any(count != 1 for count in variants.values()):
        return EvidenceCoverage.INCOMPLETE
    syllabifications = tuple(
        pronunciation.syllabification
        for pronunciation in evidence.pronunciations.items
    )
    if any(syllabification is None for syllabification in syllabifications):
        if all(syllabification is None for syllabification in syllabifications):
            return EvidenceCoverage.UNAVAILABLE
        return EvidenceCoverage.INCOMPLETE
    if any(
        syllabification.method is SyllabificationMethod.HEURISTIC
        for syllabification in syllabifications
        if syllabification is not None
    ):
        return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _consonant_le_coverage(
    evidence: WordEvidence,
    findings: tuple[Finding, ...],
) -> EvidenceCoverage:
    # Final consonant-le has a necessary spelling precondition. If it is
    # absent, pronunciation evidence cannot make the category apply.
    if len(evidence.word.text) < 3 or not evidence.word.text.endswith("le"):
        return EvidenceCoverage.COMPLETE
    coverage = _syllable_shape_coverage(
        evidence, Category.CONSONANT_LE_SYLLABLE, findings
    )
    if coverage is not EvidenceCoverage.COMPLETE:
        return coverage
    feature_data = tuple(
        pronunciation.phoneme_features
        for pronunciation in evidence.pronunciations.items
    )
    if any(features is None for features in feature_data):
        if all(features is None for features in feature_data):
            return EvidenceCoverage.UNAVAILABLE
        return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _morphology_coverage(
    evidence: WordEvidence,
    findings: tuple[Finding, ...],
) -> EvidenceCoverage:
    provider_result = evidence.inflections
    if provider_result.state in (EvidenceState.UNCONFIGURED, EvidenceState.FAILED):
        return EvidenceCoverage.UNAVAILABLE
    if provider_result.state is EvidenceState.NO_ENTRY:
        return EvidenceCoverage.COMPLETE
    for candidate in provider_result.items:
        if not any(
            finding.span == candidate.suffix_span
            and finding.details.get("base", "").casefold() == candidate.base.casefold()
            and finding.details.get("inflection") == candidate.inflection
            for finding in findings
        ):
            return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _compound_coverage(
    evidence: WordEvidence,
    findings: tuple[Finding, ...],
) -> EvidenceCoverage:
    provider_result = evidence.compounds
    if provider_result.state in (EvidenceState.UNCONFIGURED, EvidenceState.FAILED):
        return EvidenceCoverage.UNAVAILABLE
    if provider_result.state is EvidenceState.NO_ENTRY:
        return EvidenceCoverage.COMPLETE
    for candidate in provider_result.items:
        components = tuple(
            component.word.casefold() for component in candidate.components
        )
        if not any(
            finding.details.get("component_count") == str(len(components))
            and tuple(
                finding.details.get(f"component_{index}", "").casefold()
                for index in range(1, len(components) + 1)
            ) == components
            for finding in findings
        ):
            return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _silent_e_coverage(evidence: WordEvidence, findings: tuple[Finding, ...]) -> EvidenceCoverage:
    provider_result = evidence.silent_e_patterns
    # A silent-e pattern requires final e. A supplied candidate despite the
    # missing spelling precondition is malformed/incomplete, not a finding.
    if not evidence.word.text.endswith("e"):
        return (
            EvidenceCoverage.INCOMPLETE
            if provider_result.items
            else EvidenceCoverage.COMPLETE
        )
    if provider_result.state in (EvidenceState.UNCONFIGURED, EvidenceState.FAILED):
        return EvidenceCoverage.UNAVAILABLE
    alignment_coverage = _provider_alignment_coverage(evidence)
    if alignment_coverage is not EvidenceCoverage.COMPLETE:
        return alignment_coverage
    if provider_result.state is EvidenceState.NO_ENTRY:
        return EvidenceCoverage.COMPLETE
    for candidate in provider_result.items:
        if not any(
            finding.details.get("relation") == candidate.relation.value
            and finding.details.get("silent_e_span") == (
                f"{candidate.silent_e_span.start}:{candidate.silent_e_span.end}"
            )
            and finding.pronunciation_variant == candidate.pronunciation_variant
            for finding in findings
        ):
            return EvidenceCoverage.INCOMPLETE
    return EvidenceCoverage.COMPLETE


def _coverage_assessments(
    evidence: WordEvidence,
    findings_by_category: dict[Category, tuple[Finding, ...]],
    provider_coverage: dict[Category, EvidenceCoverage],
) -> dict[Category, CategoryAssessment]:
    digraph_candidates = any(
        candidate.family is PatternFamily.CONSONANT_DIGRAPH
        for candidate in evidence.patterns
    )
    vowel_candidates = any(
        candidate.family is PatternFamily.VOWEL_GRAPHEME
        for candidate in evidence.patterns
    )
    blend_candidates = any(
        candidate.family is PatternFamily.CONSONANT_BLEND
        for candidate in evidence.patterns
    )
    shape_findings = tuple(
        finding for finding in findings_by_category[Category.CVC]
    )
    cvcc_findings = tuple(
        finding for finding in findings_by_category[Category.CVCC]
    )
    return {
        Category.CVC: CategoryAssessment(
            Category.CVC, shape_findings,
            _syllable_shape_coverage(evidence, Category.CVC, shape_findings)
        ),
        Category.CVCC: CategoryAssessment(
            Category.CVCC, cvcc_findings,
            _syllable_shape_coverage(evidence, Category.CVCC, cvcc_findings)
        ),
        Category.CLOSED_SYLLABLE: CategoryAssessment(
            Category.CLOSED_SYLLABLE,
            findings_by_category[Category.CLOSED_SYLLABLE],
            _syllable_shape_coverage(
                evidence, Category.CLOSED_SYLLABLE,
                findings_by_category[Category.CLOSED_SYLLABLE],
            ),
        ),
        Category.OPEN_SYLLABLE: CategoryAssessment(
            Category.OPEN_SYLLABLE,
            findings_by_category[Category.OPEN_SYLLABLE],
            _syllable_shape_coverage(
                evidence, Category.OPEN_SYLLABLE,
                findings_by_category[Category.OPEN_SYLLABLE],
            ),
        ),
        Category.CONSONANT_LE_SYLLABLE: CategoryAssessment(
            Category.CONSONANT_LE_SYLLABLE,
            findings_by_category[Category.CONSONANT_LE_SYLLABLE],
            _consonant_le_coverage(
                evidence, findings_by_category[Category.CONSONANT_LE_SYLLABLE]
            ),
        ),
        Category.MULTISYLLABIC_WORD: CategoryAssessment(
            Category.MULTISYLLABIC_WORD,
            findings_by_category[Category.MULTISYLLABIC_WORD],
            _syllabification_coverage(evidence),
        ),
        Category.R_CONTROLLED_VOWEL: CategoryAssessment(
            Category.R_CONTROLLED_VOWEL,
            findings_by_category[Category.R_CONTROLLED_VOWEL],
            provider_coverage[Category.R_CONTROLLED_VOWEL],
        ),
        Category.DIPHTHONG: CategoryAssessment(
            Category.DIPHTHONG,
            findings_by_category[Category.DIPHTHONG],
            provider_coverage[Category.DIPHTHONG],
        ),
        Category.IRREGULAR_WORD: CategoryAssessment(
            Category.IRREGULAR_WORD,
            findings_by_category[Category.IRREGULAR_WORD],
            provider_coverage[Category.IRREGULAR_WORD],
        ),
        Category.CONSONANT_DIGRAPH: CategoryAssessment(
            Category.CONSONANT_DIGRAPH,
            findings_by_category[Category.CONSONANT_DIGRAPH],
            _candidate_coverage(evidence, has_candidates=digraph_candidates),
        ),
        Category.VOWEL_TEAM: CategoryAssessment(
            Category.VOWEL_TEAM,
            findings_by_category[Category.VOWEL_TEAM],
            _candidate_coverage(
                evidence,
                has_candidates=vowel_candidates,
                requires_phoneme_kinds=True,
            ),
        ),
        Category.CONSONANT_BLEND: CategoryAssessment(
            Category.CONSONANT_BLEND,
            findings_by_category[Category.CONSONANT_BLEND],
            _candidate_coverage(
                evidence,
                has_candidates=blend_candidates,
                requires_phoneme_kinds=True,
                requires_syllabification=True,
            ),
        ),
        Category.SILENT_LETTER: CategoryAssessment(
            Category.SILENT_LETTER,
            findings_by_category[Category.SILENT_LETTER],
            _provider_alignment_coverage(evidence),
        ),
        Category.SILENT_E: CategoryAssessment(
            Category.SILENT_E,
            findings_by_category[Category.SILENT_E],
            _silent_e_coverage(evidence, findings_by_category[Category.SILENT_E]),
        ),
        Category.INFLECTIONAL_ENDING: CategoryAssessment(
            Category.INFLECTIONAL_ENDING,
            findings_by_category[Category.INFLECTIONAL_ENDING],
            _morphology_coverage(
                evidence, findings_by_category[Category.INFLECTIONAL_ENDING]
            ),
        ),
        Category.COMPOUND_WORD: CategoryAssessment(
            Category.COMPOUND_WORD,
            findings_by_category[Category.COMPOUND_WORD],
            _compound_coverage(evidence, findings_by_category[Category.COMPOUND_WORD]),
        ),
    }


def _provider_diagnostics(evidence: WordEvidence) -> tuple[str, ...]:
    results = (
        evidence.pronunciations,
        evidence.alignments,
        evidence.lexical_entry,
        evidence.inflections,
        evidence.compounds,
        evidence.silent_e_patterns,
        evidence.r_controlled_patterns,
        evidence.diphthong_patterns,
        evidence.irregularities,
    )
    return tuple(
        f"Provider {result.provider_id or '<unconfigured>'} failed: {result.error}"
        for result in results
        if result.state is EvidenceState.FAILED
    )


def _invalid_word(word: str, error: Exception) -> WordAnalysis:
    return WordAnalysis(
        original_word=word,
        normalized_word="",
        status=WordStatus.INVALID_INPUT,
        categories=(),
        diagnostics=(str(error),),
    )


def _resolve_options(
    config: AnalysisConfig | None,
    providers: AnalysisProviders | None,
) -> tuple[AnalysisConfig, AnalysisProviders]:
    if config is not None and not isinstance(config, AnalysisConfig):
        raise TypeError("config must be an AnalysisConfig or None")
    if providers is not None and not isinstance(providers, AnalysisProviders):
        raise TypeError("providers must be an AnalysisProviders or None")
    return (
        config if config is not None else AnalysisConfig(),
        providers if providers is not None else AnalysisProviders(),
    )


def analyze_word(
    word: str,
    *,
    config: AnalysisConfig | None = None,
    providers: AnalysisProviders | None = None,
) -> WordAnalysis:
    """Analyze one expected spelling and return all currently assessable categories.

    Provider injection is explicit because no concrete resource is selected
    for the package. Categories with unconfigured evidence providers are
    included as unavailable.
    """

    if not isinstance(word, str):
        raise TypeError("word must be a string")
    selected_config, selected_providers = _resolve_options(config, providers)
    try:
        normalize_word(word)
    except ValueError as error:
        return _invalid_word(word, error)
    evidence = collect_word_evidence(
        word,
        selected_providers,
        profile=selected_config.pronunciation_profile,
    )

    findings_by_category: dict[Category, tuple[Finding, ...]] = {
        Category.CVC: (),
        Category.CVCC: (),
        Category.CLOSED_SYLLABLE: (),
        Category.OPEN_SYLLABLE: (),
        Category.CONSONANT_LE_SYLLABLE: (),
        Category.MULTISYLLABIC_WORD: (),
        Category.R_CONTROLLED_VOWEL: (),
        Category.DIPHTHONG: (),
        Category.IRREGULAR_WORD: (),
        Category.CONSONANT_DIGRAPH: detect_consonant_digraphs(evidence),
        Category.VOWEL_TEAM: detect_vowel_teams(evidence),
        Category.CONSONANT_BLEND: detect_consonant_blends(evidence),
        Category.SILENT_LETTER: detect_silent_letters(evidence),
        Category.SILENT_E: detect_silent_e_patterns(evidence),
        Category.INFLECTIONAL_ENDING: detect_inflectional_endings(evidence),
        Category.COMPOUND_WORD: detect_compound_words(evidence),
    }
    shape_findings = detect_syllable_shapes(evidence)
    findings_by_category[Category.CVC] = tuple(
        finding for finding in shape_findings if finding.category is Category.CVC
    )
    findings_by_category[Category.CVCC] = tuple(
        finding for finding in shape_findings if finding.category is Category.CVCC
    )
    syllable_findings = detect_syllable_categories(evidence)
    for category in (
        Category.CLOSED_SYLLABLE,
        Category.OPEN_SYLLABLE,
        Category.CONSONANT_LE_SYLLABLE,
        Category.MULTISYLLABIC_WORD,
    ):
        findings_by_category[category] = tuple(
            finding for finding in syllable_findings if finding.category is category
        )
    provider_coverage: dict[Category, EvidenceCoverage] = {}
    for category, provider_result, granularity in (
        (Category.R_CONTROLLED_VOWEL, evidence.r_controlled_patterns, Granularity.SYLLABLE),
        (Category.DIPHTHONG, evidence.diphthong_patterns, Granularity.SEGMENT),
        (Category.IRREGULAR_WORD, evidence.irregularities, Granularity.WORD),
    ):
        category_findings, coverage = resolve_pronunciation_patterns(
            evidence, provider_result, category, granularity
        )
        findings_by_category[category] = category_findings
        provider_coverage[category] = coverage
    assessments = _coverage_assessments(
        evidence, findings_by_category, provider_coverage
    )
    categories = build_category_results(
        assessments,
        include_not_found=selected_config.include_not_found,
    )
    status = (
        WordStatus.PARTIAL
        if any(
            result.status in (AnalysisStatus.UNCERTAIN, AnalysisStatus.UNAVAILABLE)
            for result in categories
        )
        else WordStatus.ANALYZED
    )
    return WordAnalysis(
        original_word=evidence.word.original,
        normalized_word=evidence.word.text,
        status=status,
        categories=categories,
        diagnostics=_provider_diagnostics(evidence),
    )


def analyze_assessment(
    words: Iterable[str],
    *,
    config: AnalysisConfig | None = None,
    providers: AnalysisProviders | None = None,
) -> AssessmentAnalysis:
    """Analyze an ordered word iterable for one caller-defined assessment."""

    selected_config, selected_providers = _resolve_options(config, providers)
    if isinstance(words, str):
        raise TypeError("words must be an iterable of strings, not one string")
    try:
        iterator = iter(words)
    except TypeError as error:
        raise TypeError("words must be an iterable of strings") from error

    results: list[WordAnalysis] = []
    for word in iterator:
        if not isinstance(word, str):
            # Do not retain an arbitrary object's repr; it may contain data
            # unrelated to word analysis. Batch position preserves association.
            results.append(_invalid_word("", TypeError("assessment item must be a string")))
            continue
        results.append(
            analyze_word(word, config=selected_config, providers=selected_providers)
        )
    return AssessmentAnalysis(words=tuple(results))
