from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
PLANNING = ROOT / "planning"
REVIEW = PLANNING / "reviews" / "dev-v0.1-2026-12-11-profile-pending"


def _load(filename: str, name: str):
    spec = importlib.util.spec_from_file_location(name, PLANNING / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review_integrity = _load("45-review-integrity-validator.py", "review_integrity_validator")
reviewed_dataset = _load("46-reviewed-dataset-validator.py", "reviewed_dataset_validator")
capture_validator = _load("47-evaluation-capture-validator.py", "evaluation_capture_validator")


class HumanGatedValidatorTests(unittest.TestCase):
    def test_pending_review_workspace_is_structurally_valid_but_not_promotion_ready(self) -> None:
        seed = PLANNING / "review-set-v0.1.json"
        workbook = REVIEW / "annotation-workbook.csv"
        manifest = REVIEW / "reconciliation-manifest.csv"

        summary, errors = review_integrity.validate(seed, workbook, manifest)
        strict_summary, strict_errors = review_integrity.validate(
            seed, workbook, manifest, require_promotion_ready=True,
        )

        self.assertEqual(errors, [])
        self.assertTrue(summary["valid"])
        self.assertEqual(summary["promotion_eligible_rows"], 0)
        self.assertFalse(strict_summary["valid"])
        self.assertTrue(any("no rows are eligible" in error for error in strict_errors))

    def test_draft_seed_is_not_accepted_as_a_reviewed_dataset(self) -> None:
        seed = PLANNING / "review-set-v0.1.json"

        summary, errors = reviewed_dataset.validate(seed, seed)

        self.assertFalse(summary["valid"])
        self.assertGreater(summary["error_count"], 0)
        self.assertTrue(any("schema_version" in error for error in errors))

    def test_reviewed_dataset_validator_accepts_structure_and_rejects_unsupported_negative(self) -> None:
        seed_path = ROOT / "seed.json"
        dataset_path = ROOT / "reviewed.json"
        seed = {"cases": [{
            "id": "DEV-001", "split": "development", "word": "cat",
            "source": "synthetic-test-source", "expected_findings": [], "negative_checks": [],
        }]}
        annotation = {
            "case_id": "DEV-001", "word": "cat", "source_ref": "synthetic-test-source",
            "pronunciation_profile": "synthetic-test-profile", "annotation_revision": "1",
            "review_state": "validated", "reviewer": "synthetic-test-reviewer",
            "adjudicator": "synthetic-test-adjudicator", "rationale": "validator fixture",
            "review_date": "2026-12-14", "sources": ["synthetic-test-source"],
            "pronunciation_variants": [],
            "category_evidence": {
                category: {"status": "unavailable", "reason": "synthetic structural fixture"}
                for category in reviewed_dataset.VALID_CATEGORIES
            },
            "findings": [], "negative_checks": [],
        }
        dataset = {
            "schema_version": "1.0", "dataset_id": "synthetic-test-dataset",
            "dataset_state": "validated", "created_date": "2026-12-14",
            "dataset_revision": "1", "seed_dataset": seed_path.name,
            "review_protocol": "synthetic test fixture", "annotations": [annotation],
        }
        payloads = {
            seed_path.name: json.dumps(seed),
            dataset_path.name: json.dumps(dataset),
        }
        original_read_text = Path.read_text
        original_read_bytes = Path.read_bytes

        def read_text_fixture(path: Path, *args, **kwargs):
            if path.name in payloads:
                return payloads[path.name]
            return original_read_text(path, *args, **kwargs)

        def read_bytes_fixture(path: Path):
            if path.name in payloads:
                return payloads[path.name].encode("utf-8")
            return original_read_bytes(path)

        with patch.object(Path, "read_text", read_text_fixture), \
                patch.object(Path, "read_bytes", read_bytes_fixture):
            summary, errors = reviewed_dataset.validate(seed_path, dataset_path)
            self.assertEqual(errors, [])
            self.assertTrue(summary["valid"])

            annotation["negative_checks"] = [{
                "category": "cvc", "status": "not_found", "target": "whole word",
                "rationale": "synthetic invalid negative", "evidence_refs": ["fixture"],
            }]
            dataset["annotations"] = [annotation]
            payloads[dataset_path.name] = json.dumps(dataset)
            rejected_summary, rejected_errors = reviewed_dataset.validate(seed_path, dataset_path)

        self.assertFalse(rejected_summary["valid"])
        self.assertTrue(any("not_found requires complete evidence" in error for error in rejected_errors))

    def test_actual_unconfigured_capture_passes_structure_but_cannot_be_scored(self) -> None:
        seed_path = PLANNING / "review-set-v0.1.json"
        capture_path = REVIEW / "37-unconfigured-baseline.csv"
        seed_errors: list[str] = []
        seed = capture_validator.load_seed(seed_path, seed_errors)
        rows = capture_validator.read_csv(
            capture_path, capture_validator.DETECTOR_COLUMNS, seed_errors,
        )
        summary = capture_validator.validate_detector_capture(rows, seed, seed_errors)

        self.assertEqual(seed_errors, [])
        self.assertEqual(summary["rows"], 640)
        self.assertEqual(summary["reviewed_evidence_complete_rows"], 0)
        self.assertFalse(summary["scoring_eligible"])

    def test_provider_capture_checks_returned_variant_count_and_explicit_comparison_state(self) -> None:
        row = {
            "case_id": "DEV-001", "word": "cat", "provider": "synthetic-provider",
            "provider_version": "test-1", "pronunciation_profile": "synthetic-profile",
            "source_url_or_citation": "synthetic fixture", "license": "test-only",
            "offline_behavior": "offline", "lookup_status": "returned", "variant_count": "1",
            "reviewer_agreement": "not_compared",
        }
        seed = {"DEV-001": "cat"}
        errors: list[str] = []

        summary = capture_validator.validate_provider_capture([row], seed, errors)

        self.assertEqual(errors, [])
        self.assertEqual(summary["lookup_statuses"], {"returned": 1})
        row["variant_count"] = "0"
        invalid_errors: list[str] = []
        capture_validator.validate_provider_capture([row], seed, invalid_errors)
        self.assertTrue(any("returned lookup needs variant_count" in error for error in invalid_errors))

    def test_detector_capture_rejects_gold_matches_on_pending_rows(self) -> None:
        seed_errors: list[str] = []
        seed = capture_validator.load_seed(
            PLANNING / "review-set-v0.1.json", seed_errors,
        )
        capture_path = REVIEW / "37-unconfigured-baseline.csv"
        rows = capture_validator.read_csv(
            capture_path, capture_validator.DETECTOR_COLUMNS, seed_errors,
        )
        target = next(row for row in rows if row["case_id"] == "DEV-001" and row["category"] == "cvc")
        target["matched_gold_instance_ids"] = "invented-gold-id"
        errors: list[str] = []

        summary = capture_validator.validate_detector_capture(rows, seed, errors)

        self.assertEqual(summary["reviewed_evidence_complete_rows"], 0)
        self.assertFalse(summary["scoring_eligible"])
        self.assertTrue(any("although gold is pending" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
