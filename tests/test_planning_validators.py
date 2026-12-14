from __future__ import annotations

import csv
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def _load(filename: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "planning" / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


triage = _load("49-triage-queue-generator.py", "triage_queue_generator")
coverage = _load("50-provider-coverage-summary.py", "provider_coverage_summary")
scorecard = _load("52-scorecard-validator.py", "scorecard_validator")
release = _load("53-release-readiness-validator.py", "release_validator")
host_decisions = _load("54-host-decision-register-validator.py", "host_decision_validator")


class PlanningValidatorTests(unittest.TestCase):
    @staticmethod
    def _patched_opens(contents: dict[str, str]):
        original_open = Path.open

        def open_fixture(path: Path, *args, **kwargs):
            if path.name in contents:
                return io.StringIO(contents[path.name], newline="")
            return original_open(path, *args, **kwargs)

        return patch.object(Path, "open", open_fixture)

    def test_triage_queue_contains_only_recorded_reviewed_mismatches(self) -> None:
        seed = {"cases": [
            {"id": "DEV-001", "split": "development", "word": "cat"},
            {"id": "HOLD-001", "split": "held_out_candidate", "word": "dog"},
        ]}
        headers = (
            "case_id", "word", "category", "run_id", "system_revision",
            "pronunciation_profile", "output_status", "findings_json",
            "evidence_complete", "gold_annotation_state", "unmatched_prediction_ids",
            "unmatched_gold_instance_ids",
        )
        rows = []
        for category in triage.CATEGORIES:
            is_target = category == "cvc"
            rows.append({
                "case_id": "DEV-001", "word": "cat", "category": category,
                "run_id": "run-1", "system_revision": "rev-1",
                "pronunciation_profile": "profile-1",
                "output_status": "supported" if is_target else "not_found",
                "findings_json": json.dumps([{"prediction_id": "p1"}] if is_target else []),
                "evidence_complete": "yes" if is_target else "unknown",
                "gold_annotation_state": "reviewed" if is_target else "pending",
                "unmatched_prediction_ids": "p1" if is_target else "",
                "unmatched_gold_instance_ids": "g1" if is_target else "",
            })
        capture = io.StringIO(newline="")
        writer = csv.DictWriter(capture, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)
        content = {"seed.json": json.dumps(seed), "capture.csv": capture.getvalue()}
        original_read_text = Path.read_text

        def read_fixture(path: Path, *args, **kwargs):
            if path.name == "seed.json":
                return content[path.name]
            return original_read_text(path, *args, **kwargs)

        with self._patched_opens(content), patch.object(Path, "read_text", read_fixture):
            queue = triage.generate_queue(ROOT / "seed.json", ROOT / "capture.csv")

        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["case_id"], "DEV-001")
        self.assertEqual(queue[0]["prediction_ids"], "p1")
        self.assertEqual(queue[0]["gold_instance_ids"], "g1")
        self.assertEqual(queue[0]["primary_diagnosis"], "")

    def test_provider_coverage_summary_counts_only_intended_development_cases(self) -> None:
        seed_path = ROOT / "planning" / "review-set-v0.1.json"
        words, intended = coverage.load_seed(seed_path)
        fields = tuple(coverage.REQUIRED_COLUMNS)
        rows = []
        for case_id, word in words.items():
            rows.append({
                "case_id": case_id, "word": word, "provider": "provider-a",
                "provider_version": "1", "pronunciation_profile": "profile-a",
                "source_url_or_citation": "synthetic", "license": "test-only",
                "offline_behavior": "offline", "lookup_status": "returned",
                "evidence_complete_categories": "cvc" if case_id in intended["cvc"] else "",
                "reviewer_agreement": "pending",
            })
        capture = io.StringIO(newline="")
        writer = csv.DictWriter(capture, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

        with self._patched_opens({"capture.csv": capture.getvalue()}):
            summary = coverage.summarize(seed_path, ROOT / "capture.csv")

        cvc = next(row for row in summary if row["category"] == "cvc")
        self.assertEqual(int(cvc["cases_requiring_category_evidence"]), len(intended["cvc"]))
        self.assertEqual(cvc["returned_lookups"], str(len(intended["cvc"])))
        self.assertEqual(cvc["evidence_complete_cases"], str(len(intended["cvc"])))
        self.assertEqual(cvc["lookup_coverage"], "1.000000")

    @staticmethod
    def _valid_scorecard() -> str:
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=scorecard.REQUIRED_FIELDS)
        writer.writeheader()
        for category in scorecard.CATEGORIES:
            writer.writerow({
                "category": category, "system_version": "rev-1",
                "pronunciation_profile": "profile-a", "annotation_revision": "ann-1",
                "eligible_cases": 2, "cases_requiring_category_evidence": 2,
                "supported_outputs": 1, "not_found_outputs": 1,
                "uncertain_outputs": 0, "unavailable_outputs": 0,
                "gold_positive_instances": 1, "gold_negative_cases": 1,
                "true_positive_instances": 1, "false_positive_instances": 0,
                "false_negative_instances": 0, "span_correct_instances": 1,
                "span_attempted_instances": 1, "precision": "1.000000",
                "recall": "1.000000", "exact_span_accuracy": "1.000000",
                "evidence_coverage": "1.000000", "abstention_rate": "0.000000",
            })
        return stream.getvalue()

    def test_scorecard_validator_accepts_consistent_metrics_and_rejects_tampered_rate(self) -> None:
        valid = self._valid_scorecard()
        with self._patched_opens({"scorecard.csv": valid}):
            self.assertEqual(scorecard.validate(ROOT / "scorecard.csv"), [])

        rows = list(csv.DictReader(io.StringIO(valid)))
        rows[0]["precision"] = "0.500000"
        tampered = io.StringIO(newline="")
        writer = csv.DictWriter(tampered, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
        with self._patched_opens({"scorecard.csv": tampered.getvalue()}):
            errors = scorecard.validate(ROOT / "scorecard.csv")
        self.assertTrue(any("precision does not match" in error for error in errors))

    def test_release_validator_distinguishes_open_gates_from_bad_structure(self) -> None:
        fields = tuple(release.REQUIRED_COLUMNS)
        ready = io.StringIO(newline="")
        writer = csv.DictWriter(ready, fieldnames=fields)
        writer.writeheader()
        writer.writerow({"gate": "g1", "release_blocking": "yes", "status": "ready",
                         "evidence": "evidence.md", "owner_next_action": "maintainer signoff"})
        writer.writerow({"gate": "g2", "release_blocking": "no", "status": "pending",
                         "evidence": "", "owner_next_action": "wait for review"})
        with self._patched_opens({"release.csv": ready.getvalue()}):
            summary, errors = release.validate(ROOT / "release.csv")
        self.assertEqual(errors, [])
        self.assertTrue(summary["ready_for_release"])

        pending = io.StringIO(newline="")
        writer = csv.DictWriter(pending, fieldnames=fields)
        writer.writeheader()
        writer.writerow({"gate": "g1", "release_blocking": "yes", "status": "pending",
                         "evidence": "", "owner_next_action": "review required"})
        with self._patched_opens({"release.csv": pending.getvalue()}):
            summary, errors = release.validate(ROOT / "release.csv")
        self.assertEqual(errors, [])
        self.assertFalse(summary["ready_for_release"])
        self.assertEqual(summary["open_blocking_gates"], 1)

    def test_host_decision_validator_reports_open_items_and_checks_resolved_evidence(self) -> None:
        fields = tuple(host_decisions.REQUIRED_COLUMNS)
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for index in range(1, 13):
            writer.writerow({
                "decision_id": f"HOST-{index:02d}", "area": "integration",
                "question": "decision question", "options": "A;B",
                "current_proposal": "A", "status": "open", "decision_owner": "",
                "decision_date": "", "decision": "", "rationale": "",
                "evidence_or_constraint": "", "dependent_work": "follow-up",
            })
        open_register = stream.getvalue()
        with self._patched_opens({"decisions.csv": open_register}):
            summary, errors = host_decisions.validate(ROOT / "decisions.csv")
        self.assertEqual(errors, [])
        self.assertEqual(summary["open_decisions"], 12)
        self.assertFalse(summary["decisions_complete"])

        rows = list(csv.DictReader(io.StringIO(open_register)))
        rows[0].update({
            "status": "decided", "decision_owner": "host-team", "decision_date": "2026-12-14",
            "decision": "A", "rationale": "documented choice", "evidence_or_constraint": "host note",
        })
        rows[0]["decision_owner"] = ""
        invalid = io.StringIO(newline="")
        writer = csv.DictWriter(invalid, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
        with self._patched_opens({"decisions.csv": invalid.getvalue()}):
            _, errors = host_decisions.validate(ROOT / "decisions.csv")
        self.assertTrue(any("requires decision_owner" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
