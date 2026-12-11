from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REVIEW = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from phonics_classifier import AnalysisProviders, analyze_word  # noqa: E402
from phonics_classifier._pipeline import collect_word_evidence  # noqa: E402

seed = json.loads((REVIEW / "review-set-v0.1.source-copy.json").read_text(encoding="utf-8"))
cases = [case for case in seed["cases"] if case["split"] == "development"]
source_hash = hashlib.sha256()
for source_path in sorted((ROOT / "src").rglob("*.py")):
    source_hash.update(source_path.relative_to(ROOT).as_posix().encode("utf-8"))
    source_hash.update(b"\0")
    source_hash.update(source_path.read_bytes())
    source_hash.update(b"\0")
revision = f"working-tree-src-sha256:{source_hash.hexdigest()}"
run_id = "baseline-no-providers-2026-12-11"
fields = [
    "case_id", "word", "category", "run_id", "system_revision", "provider_configuration",
    "pronunciation_profile", "output_status", "findings_json", "evidence_complete",
    "gold_annotation_state", "matched_gold_instance_ids", "unmatched_prediction_ids",
    "unmatched_gold_instance_ids", "provider_outcomes_json", "diagnostics", "reviewer_notes",
]
rows = []
status_counts: Counter[str] = Counter()
provider_counts: Counter[str] = Counter()
providers = AnalysisProviders()

for case in cases:
    word = case["word"]
    result = analyze_word(word, providers=providers)
    evidence = collect_word_evidence(word, providers)
    outcomes = {
        name: {"state": item.state.value, "provider_id": item.provider_id, "item_count": len(item.items), "error": item.error}
        for name, item in (
            ("pronunciation", evidence.pronunciations),
            ("alignment", evidence.alignments),
            ("lexical", evidence.lexical_entry),
            ("morphology", evidence.inflections),
            ("compound", evidence.compounds),
            ("silent_e", evidence.silent_e_patterns),
            ("r_controlled", evidence.r_controlled_patterns),
            ("diphthong", evidence.diphthong_patterns),
            ("irregularity", evidence.irregularities),
        )
    }
    provider_counts.update(item["state"] for item in outcomes.values())
    for category_result in result.categories:
        findings = []
        for index, finding in enumerate(category_result.findings, 1):
            span = finding.span
            findings.append({
                "prediction_id": f"{case['id']}-{category_result.category.value}-{index}",
                "category": category_result.category.value,
                "span_start": span.start if span else None,
                "span_end": span.end if span else None,
                "span_text": finding.matched_text,
                "syllable_index": finding.syllable_index,
                "variant_id": finding.pronunciation_variant,
                "evidence_refs": list(finding.evidence_sources),
                "rationale": finding.rationale,
                "details": dict(finding.details),
            })
        status = category_result.status.value
        status_counts[status] += 1
        rows.append({
            "case_id": case["id"], "word": word, "category": category_result.category.value,
            "run_id": run_id, "system_revision": revision,
            "provider_configuration": "AnalysisProviders() (all providers unconfigured)",
            "pronunciation_profile": "unspecified; no provider configured",
            "output_status": status, "findings_json": json.dumps(findings, ensure_ascii=False),
            "evidence_complete": "unknown", "gold_annotation_state": "pending",
            "matched_gold_instance_ids": "", "unmatched_prediction_ids": "",
            "unmatched_gold_instance_ids": "", "provider_outcomes_json": json.dumps(outcomes, sort_keys=True),
            "diagnostics": json.dumps({"word_status": result.status.value, "category_explanation": category_result.explanation, "word_diagnostics": result.diagnostics}, ensure_ascii=False),
            "reviewer_notes": "Exploratory unconfigured baseline only; not scored and not a provider evaluation.",
        })

out = REVIEW / "37-unconfigured-baseline.csv"
with out.open("w", newline="", encoding="utf-8-sig") as stream:
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
summary = {
    "run_id": run_id,
    "system_revision": revision,
    "package_version": "0.1.0",
    "seed": "review-set-v0.1 schema 0.1; development split only",
    "development_cases": len(cases),
    "captured_case_category_rows": len(rows),
    "pronunciation_profile": None,
    "provider_configuration": "all unconfigured",
    "gold_annotation_state": "pending for every row",
    "scoring_eligible": False,
    "status_counts": dict(status_counts),
    "provider_outcome_counts_per_word": dict(provider_counts),
    "held_out_cases_used": 0,
    "limitations": ["This is a debugging baseline, not a provider comparison or quality evaluation.", "No human annotations or evidence-completeness judgments were used.", "Do not treat draft seed expectations as gold labels."],
}
(REVIEW / "37-unconfigured-baseline-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
