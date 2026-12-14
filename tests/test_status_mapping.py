from __future__ import annotations

import unittest

from phonics_classifier import (
    AnalysisStatus,
    Category,
    Finding,
    Granularity,
    Span,
)
from phonics_classifier._statuses import (
    CategoryAssessment,
    EvidenceCoverage,
    build_category_results,
    resolve_category_result,
)


def _finding(category: Category, start: int = 0, end: int = 2) -> Finding:
    return Finding(
        category=category,
        granularity=Granularity.SEGMENT,
        status=AnalysisStatus.SUPPORTED,
        rationale="test fixture evidence",
        span=Span(start, end),
        matched_text="sh",
        evidence_sources=("test-fixture",),
    )


class CategoryStatusMappingTests(unittest.TestCase):
    def test_assessments_require_immutable_finding_tuples(self) -> None:
        with self.assertRaisesRegex(TypeError, "tuple of Finding"):
            CategoryAssessment(
                Category.CVC, [], EvidenceCoverage.COMPLETE,  # type: ignore[arg-type]
            )

    def test_include_not_found_requires_a_boolean(self) -> None:
        with self.assertRaisesRegex(TypeError, "must be a boolean"):
            build_category_results({}, include_not_found=1)  # type: ignore[arg-type]

    def test_empty_results_reflect_each_coverage_state(self) -> None:
        expected = {
            EvidenceCoverage.COMPLETE: AnalysisStatus.NOT_FOUND,
            EvidenceCoverage.INCOMPLETE: AnalysisStatus.UNCERTAIN,
            EvidenceCoverage.UNAVAILABLE: AnalysisStatus.UNAVAILABLE,
        }
        for coverage, status in expected.items():
            with self.subTest(coverage=coverage):
                result = resolve_category_result(CategoryAssessment(
                    Category.CONSONANT_DIGRAPH, (), coverage,
                ))
                self.assertEqual(result.status, status)
                self.assertEqual(result.findings, ())

    def test_supported_finding_survives_incomplete_coverage_and_duplicates_collapse(self) -> None:
        finding = _finding(Category.CONSONANT_DIGRAPH)
        result = resolve_category_result(CategoryAssessment(
            Category.CONSONANT_DIGRAPH,
            (finding, finding),
            EvidenceCoverage.INCOMPLETE,
        ))

        self.assertEqual(result.status, AnalysisStatus.SUPPORTED)
        self.assertEqual(result.findings, (finding,))
        self.assertIsNotNone(result.explanation)

    def test_overlapping_categories_keep_their_own_findings(self) -> None:
        digraph = _finding(Category.CONSONANT_DIGRAPH)
        blend = _finding(Category.CONSONANT_BLEND)
        results = build_category_results({
            Category.CONSONANT_DIGRAPH: CategoryAssessment(
                Category.CONSONANT_DIGRAPH, (digraph,), EvidenceCoverage.COMPLETE,
            ),
            Category.CONSONANT_BLEND: CategoryAssessment(
                Category.CONSONANT_BLEND, (blend,), EvidenceCoverage.COMPLETE,
            ),
        })
        by_category = {result.category: result for result in results}

        self.assertEqual(by_category[Category.CONSONANT_DIGRAPH].findings, (digraph,))
        self.assertEqual(by_category[Category.CONSONANT_BLEND].findings, (blend,))

    def test_unassessed_categories_are_unavailable_not_negative(self) -> None:
        results = build_category_results({})

        self.assertEqual(len(results), len(Category))
        self.assertTrue(all(result.status is AnalysisStatus.UNAVAILABLE for result in results))

    def test_omitting_not_found_keeps_uncertain_and_unavailable(self) -> None:
        assessments = {
            category: CategoryAssessment(category, (), coverage)
            for category, coverage in (
                (Category.CVC, EvidenceCoverage.COMPLETE),
                (Category.CVCC, EvidenceCoverage.INCOMPLETE),
                (Category.CONSONANT_BLEND, EvidenceCoverage.UNAVAILABLE),
            )
        }

        results = build_category_results(assessments, include_not_found=False)

        self.assertEqual(
            {result.status for result in results},
            {AnalysisStatus.UNCERTAIN, AnalysisStatus.UNAVAILABLE},
        )
        self.assertEqual(len(results), len(Category) - 1)


if __name__ == "__main__":
    unittest.main()
