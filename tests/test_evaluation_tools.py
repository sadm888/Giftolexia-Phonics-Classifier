from __future__ import annotations

import csv
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def _load_planning_script(filename: str, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, ROOT / "planning" / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load planning tool {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scorecard_tool = _load_planning_script("48-scorecard-generator.py", "scorecard_generator")
coverage_tool = _load_planning_script("51-provider-coverage-comparison.py", "coverage_comparison")


class EvaluationToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.seed_path = ROOT / "planning" / "review-set-v0.1.json"
        self.seed = json.loads(self.seed_path.read_text(encoding="utf-8"))

    def _capture_rows(self) -> list[dict[str, str]]:
        cats = scorecard_tool.CATEGORIES
        intended: dict[str, set[str]] = {category: set() for category in cats}
        for case in self.seed["cases"]:
            if case["split"] != "development":
                continue
            for field in ("expected_findings", "negative_checks"):
                for item in case.get(field, []):
                    category = item.get("category")
                    if category in intended:
                        intended[category].add(case["id"])

        rows: list[dict[str, str]] = []
        for case in self.seed["cases"]:
            if case["split"] != "development":
                continue
            for category in cats:
                findings: list[dict[str, object]] = []
                matched = ""
                if case["id"] == "DEV-001" and category == "cvc":
                    findings = [{"prediction_id": "p-cvc", "span_start": 0, "span_end": 3}]
                    matched = "g-cvc"
                elif category == "multisyllabic_word" and case["id"] in intended[category]:
                    findings = [{"prediction_id": "p-multi"}]
                    matched = "g-multi"
                reviewed = case["id"] in intended[category]
                rows.append({
                    "case_id": case["id"], "word": case["word"], "category": category,
                    "run_id": "synthetic-run", "system_revision": "synthetic-revision",
                    "pronunciation_profile": "synthetic-profile",
                    "output_status": "supported" if findings else "not_found",
                    "findings_json": json.dumps(findings),
                    "evidence_complete": "yes" if reviewed else "unknown",
                    "gold_annotation_state": "reviewed" if reviewed else "pending",
                    "matched_gold_instance_ids": matched,
                    "unmatched_prediction_ids": "", "unmatched_gold_instance_ids": "",
                })
        return rows

    def test_scorecard_counts_only_span_bearing_matched_predictions_as_span_correct(self) -> None:
        rows = self._capture_rows()
        with patch.object(scorecard_tool, "_read_capture", return_value=rows):
            result = scorecard_tool.build_scorecard(
                seed_path=self.seed_path, capture_path=ROOT / "synthetic-capture.csv",
                annotation_revision="synthetic-annotations", selected_profile=None,
                selected_run_id=None,
            )
        by_category = {row["category"]: row for row in result}
        self.assertEqual(by_category["cvc"]["true_positive_instances"], "1")
        self.assertEqual(by_category["cvc"]["span_correct_instances"], "1")
        multi = by_category["multisyllabic_word"]
        self.assertGreater(int(multi["true_positive_instances"]), 0)
        self.assertEqual(multi["span_correct_instances"], "0")
        self.assertEqual(multi["span_attempted_instances"], "0")
        self.assertEqual(multi["exact_span_accuracy"], "")

    def test_scorecard_rejects_overlapping_gold_ids_and_non_one_to_one_matches(self) -> None:
        rows = self._capture_rows()
        target = next(row for row in rows if row["case_id"] == "DEV-001" and row["category"] == "cvc")
        target["unmatched_gold_instance_ids"] = "g-cvc"
        with patch.object(scorecard_tool, "_read_capture", return_value=rows), \
                self.assertRaisesRegex(ValueError, "both matched and unmatched"):
            scorecard_tool.build_scorecard(
                seed_path=self.seed_path, capture_path=ROOT / "synthetic-capture.csv",
                annotation_revision="synthetic", selected_profile=None, selected_run_id=None,
            )

        rows = self._capture_rows()
        target = next(row for row in rows if row["case_id"] == "DEV-001" and row["category"] == "cvc")
        target["findings_json"] = json.dumps([
            {"prediction_id": "p-cvc", "span_start": 0, "span_end": 3},
            {"prediction_id": "p-extra", "span_start": 0, "span_end": 3},
        ])
        with patch.object(scorecard_tool, "_read_capture", return_value=rows), \
                self.assertRaisesRegex(ValueError, "one-to-one match counts disagree"):
            scorecard_tool.build_scorecard(
                seed_path=self.seed_path, capture_path=ROOT / "synthetic-capture.csv",
                annotation_revision="synthetic", selected_profile=None, selected_run_id=None,
            )

    @staticmethod
    def _provider_summary(name: str, *, corrupt_rate: bool = False,
                          denominator_adjust: int = 0) -> str:
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=coverage_tool.OUTPUT_COLUMNS)
        writer.writeheader()
        for category in coverage_tool.CATEGORIES:
            denominator = 4 + denominator_adjust
            returned = 2
            writer.writerow({
                "category": category, "provider": name, "provider_version": "1",
                "pronunciation_profile": "profile-a", "source_url_or_citation": "fixture",
                "license": "fixture", "offline_behavior": "offline",
                "cases_requiring_category_evidence": denominator,
                "returned_lookups": returned, "no_entry_lookups": denominator - returned,
                "failed_lookups": 0, "not_applicable_lookups": 0,
                "lookup_coverage": "0.250000" if corrupt_rate else f"{returned / denominator:.6f}",
                "evidence_complete_cases": 1,
                "evidence_complete_coverage": f"{1 / denominator:.6f}",
                "limitations": "synthetic fixture",
            })
        return stream.getvalue()

    def test_provider_comparison_validates_rates_and_common_denominators(self) -> None:
        content = {
            "provider-a.csv": self._provider_summary("provider-a"),
            "provider-b.csv": self._provider_summary("provider-b"),
            "provider-c.csv": self._provider_summary("provider-c", corrupt_rate=True),
            "provider-d.csv": self._provider_summary("provider-d", denominator_adjust=1),
        }
        original_open = Path.open

        def open_fixture(path: Path, *args, **kwargs):
            if path.name in content:
                return io.StringIO(content[path.name], newline="")
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", open_fixture):
            first, second = ROOT / "provider-a.csv", ROOT / "provider-b.csv"
            self.assertEqual(len(coverage_tool.compare([first, second])), 32)
            with self.assertRaisesRegex(ValueError, "does not match its counts"):
                coverage_tool.compare([first, ROOT / "provider-c.csv"])
            with self.assertRaisesRegex(ValueError, "different evidence denominators"):
                coverage_tool.compare([first, ROOT / "provider-d.csv"])


if __name__ == "__main__":
    unittest.main()
