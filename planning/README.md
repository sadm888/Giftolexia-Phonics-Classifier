# Phonics Classifier: Planning Pack

This folder turns the internship chat and two research documents into a working set of planning documents for a reusable Python package component that will be attached to and imported by the Reading App. It is developed separately for reuse, but is not a standalone application or service.

## What is established

These are requirements stated in the internship conversation:

- Build a reusable Python package in a fresh repository, developed separately so it can be attached to and imported by the Reading App.
- The main Reading App can import and call the module directly. Do not build a separate API, UI, or database for the classifier.
- Process expected words for one student's assessment at a time.
- Handle the 16 requested phonics categories and return every applicable category.
- Include closed compounds such as `sunflower` and `football`.
- The app handles spacing discrepancies during passage comparison; the classifier receives words after an actual reading error has been identified.
- Consider pronunciation variation relevant to Indian English.

## What remains a design proposal

The documents propose phoneme-aware analysis, a pronunciation lexicon, lexical resources for morphology and compounds, exact spans, explicit evidence, and uncertainty. They mention tries, Aho-Corasick, FSTs, and several extra phonics concepts as options or future work. These are not yet implementation decisions. See [05-implementation-options.md](05-implementation-options.md).

## Documents

**For a new agent:** start with [AGENT-GUIDE.md](AGENT-GUIDE.md) for the ordered what/when/where workflow, then [PROGRESS.md](PROGRESS.md) for the current phase and next action.

0. [PROGRESS.md](PROGRESS.md) — current status, completed work, and next actions for continuing the project.
1. [01-product-scope.md](01-product-scope.md) — user, inputs, outputs, scope boundaries.
2. [02-domain-model.md](02-domain-model.md) — evidence types, granularity, and multi-label model.
3. [03-category-rules.md](03-category-rules.md) — operational notes for all 16 categories.
4. [04-overlap-and-uncertainty.md](04-overlap-and-uncertainty.md) — overlap, precedence, confidence, and ambiguity.
5. [05-implementation-options.md](05-implementation-options.md) — candidate architecture, resources, and staged choices.
6. [06-assessment-data-flow.md](06-assessment-data-flow.md) — integration boundary and per-assessment processing.
7. [07-evaluation-plan.md](07-evaluation-plan.md) — annotation, coverage, and quality measures.
8. [08-open-questions.md](08-open-questions.md) — decisions to settle before or during implementation.
9. [09-algorithm-study.md](09-algorithm-study.md) — what candidate algorithms accomplish and their limits.
10. [10-work-breakdown.md](10-work-breakdown.md) — staged work checklist from the chat and source documents.
11. [11-source-coverage-checklist.md](11-source-coverage-checklist.md) — audit of chat requirements, research proposals, references, and outstanding traceability.
12. [12-full-rule-notes.md](12-full-rule-notes.md) — expanded examples, proposed conditions, and exceptions from the rule document.
13. [13-module-workflow.md](13-module-workflow.md) — end-to-end module architecture, contracts, category routing, and source-to-work traceability.
14. [AGENT-GUIDE.md](AGENT-GUIDE.md) — required navigation guide for future agents.
15. [14-public-contract.md](14-public-contract.md) — public Python input/output contract and result types.
16. [15-linguistic-decisions.md](15-linguistic-decisions.md) — Phase 3 defaults for phoneme shape, pronunciation, syllables, diphthongs, variation, and evidence.
17. [16-algorithm-resource-decisions.md](16-algorithm-resource-decisions.md) — Phase 4 evaluated algorithms/resources, decisions, trade-offs, and primary links.
18. [17-evidence-provider-contracts.md](17-evidence-provider-contracts.md) — internal pronunciation, alignment, syllable, lexical, morphology, and compound evidence contracts.
19. [18-alignment-algorithm.md](18-alignment-algorithm.md) — explicit-rule alignment algorithm, inputs, ambiguity behavior, and limits.
20. [19-consonant-digraph-detector.md](19-consonant-digraph-detector.md) — first detector contract, one-phoneme alignment rule, and unresolved status boundary.
21. [20-inflection-detector.md](20-inflection-detector.md) — morphology-backed inflection findings, span checks, and false-positive limits.
22. [21-compound-detector.md](21-compound-detector.md) — provider-attested closed compound findings and component-span validation.
23. [22-vowel-team-detector.md](22-vowel-team-detector.md) — vowel-team alignment rule and provider-supplied phoneme-kind requirement.
24. [23-consonant-blend-detector.md](23-consonant-blend-detector.md) — blend phoneme sequence, syllable, and boundary validation.
25. [24-silent-letter-detector.md](24-silent-letter-detector.md) — explicit null-alignment rule and pronounced-grapheme safeguards.
26. [25-silent-e-detector.md](25-silent-e-detector.md) — provider-validated final-e relation, alignment checks, and exception subtype.
27. [26-category-status-mapping.md](26-category-status-mapping.md) — supported/not-found/uncertain/unavailable mapping and missing-category behavior.
28. [27-analysis-orchestration.md](27-analysis-orchestration.md) — public entry points, provider injection, and partial-coverage results.
29. [28-syllable-shape-detector.md](28-syllable-shape-detector.md) — pronunciation-backed CVC/CVCC phoneme-shape findings.
30. [29-syllable-categories.md](29-syllable-categories.md) — closed/open, consonant-le, and multisyllabic findings.
31. [30-pronunciation-pattern-detectors.md](30-pronunciation-pattern-detectors.md) — provider-attested r-controlled, diphthong, and irregular-word paths.
32. [review-set-v0.1.json](review-set-v0.1.json) — draft source-based development cases and unannotated held-out candidates.
33. [31-review-set-annotation-protocol.md](31-review-set-annotation-protocol.md) — annotation, split, coverage, and scorecard rules.
34. [32-provider-coverage-matrix.md](32-provider-coverage-matrix.md) — category evidence requirements mapped to provider/resource gaps and review cases.
35. [33-review-set-coverage-audit.md](33-review-set-coverage-audit.md) — manual category-by-category positive/negative case presence audit, with gaps and limitations.
36. [34-annotation-workbook.md](34-annotation-workbook.md) — workflow and field guide for the fillable 40-case development annotation CSV.
37. [34-annotation-workbook.csv](34-annotation-workbook.csv) — blank reviewer worksheet; held-out cases are excluded.
38. [35-provider-evaluation-protocol.md](35-provider-evaluation-protocol.md) — reproducible comparison steps and evidence gates for candidate providers.
39. [35-provider-evaluation-template.csv](35-provider-evaluation-template.csv) — one-row-per-development-case capture template to copy per provider/profile.
40. [36-review-scorecard-protocol.md](36-review-scorecard-protocol.md) — score unit, matching rules, denominators, and treatment of uncertain/unavailable outputs.
41. [36-review-scorecard-template.csv](36-review-scorecard-template.csv) — blank per-category scorecard for the 16 categories.
42. [37-detector-run-capture-protocol.md](37-detector-run-capture-protocol.md) — frozen run metadata, per-category output capture, evidence eligibility, and scorecard handoff.
43. [37-detector-run-template.csv](37-detector-run-template.csv) — blank 640-row development-case/category output capture template.
44. [38-error-triage-and-refinement.md](38-error-triage-and-refinement.md) — mismatch diagnosis order, root-cause taxonomy, and rule-refinement gate.
45. [38-error-triage-template.csv](38-error-triage-template.csv) — blank register for actual run mismatches; no failures are prefilled.
46. [39-release-readiness-and-host-handoff.md](39-release-readiness-and-host-handoff.md) — release gates, handoff bundle, current blockers, and host-app responsibilities.
47. [39-release-readiness-checklist.csv](39-release-readiness-checklist.csv) — live gate register with current evidence status and next action.
48. [40-host-integration-guide.md](40-host-integration-guide.md) — concrete call/result handling guidance for the Reading App backend, with provider and verification limits.
49. [41-json-serialization-contract.md](41-json-serialization-contract.md) — proposed versioned JSON mapping for word and assessment results; host approval and implementation are pending.
50. [42-host-integration-decision-register.md](42-host-integration-decision-register.md) — decision sequence, ownership, dependencies, and current proposals for the Reading App team.
51. [42-host-integration-decisions.csv](42-host-integration-decisions.csv) — 12-row decision log for recording owner, decision, rationale, and evidence.
52. [43-review-case-inventory-and-provenance.md](43-review-case-inventory-and-provenance.md) — source-traceability limits, case-ID workflow, and reviewer instructions.
53. [43-review-case-source-inventory.csv](43-review-case-source-inventory.csv) — 40 development-case inventory joining seed targets, declared source, evidence needs, and annotation row IDs.
54. [44-annotation-reconciliation-and-integrity.md](44-annotation-reconciliation-and-integrity.md) — adjudication/promotion lifecycle, reviewed dataset structure, and integrity rules.
55. [44-review-reconciliation-template.csv](44-review-reconciliation-template.csv) — 40-row case manifest to copy per profile/review revision; all rows currently pending.
56. [45-review-integrity-validator.md](45-review-integrity-validator.md) — scope and use of the structural review-data validator.
57. [45-review-integrity-validator.py](45-review-integrity-validator.py) — dependency-free CSV/JSON integrity validator for the seed, workbook, and manifest.
58. [46-reviewed-dataset-validator.md](46-reviewed-dataset-validator.md) — reviewed reference dataset schema, integrity gates, and use instructions.
59. [46-reviewed-dataset-validator.py](46-reviewed-dataset-validator.py) — validator for profile-specific reviewed JSON datasets and frozen manifest hashes.
60. [47-evaluation-capture-validator.md](47-evaluation-capture-validator.md) — validation rules and use for provider and detector run captures.
61. [47-evaluation-capture-validator.py](47-evaluation-capture-validator.py) — structural validator for 40-row provider captures and 640-row detector captures.

For a fresh Codex session, start with the repository-level [`../AGENTS.md`](../AGENTS.md), then read [PROGRESS.md](PROGRESS.md).

## Working principle

The classifier should report evidence it can support. A spelling match alone should not be presented as proof of a sound, syllable boundary, or morphological function. Where pronunciation or lexical evidence is missing or conflicting, retain the supported spelling result and mark dependent conclusions as uncertain or unavailable.
