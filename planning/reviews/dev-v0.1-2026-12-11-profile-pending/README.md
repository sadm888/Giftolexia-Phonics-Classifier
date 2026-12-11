# Development Review Workspace

State: prepared, not annotated. This folder is a separate working copy; the source seed and templates in `planning/` remain unchanged.

## Review identity — fill before annotation

- Seed: `review-set-v0.1.json` (schema 0.1; 40 development cases)
- Annotation revision: `1`
- Pronunciation profile: **pending reviewer selection**
- Reviewer and review date: pending
- Pronunciation/provider source and version: pending
- Attachment/source-context verification: pending

Do not infer a learner's accent from identity or location. Select and document an explicit instructional pronunciation profile before recording phones or adjudicating profile-dependent categories. If comparing profiles, make a separate workspace copy for each profile.

## Files

- `review-set-v0.1.source-copy.json`: preserved draft seed reference; its expected findings are prompts, not gold labels.
- `annotation-workbook.csv`: working annotation sheet for DEV-001 through DEV-040 only.
- `reconciliation-manifest.csv`: pending case-level review/adjudication tracking sheet.
- `case-source-inventory.csv`: pointers to declared source context; these do not establish attachment-level verification.

## Order of work

1. Confirm the selected profile, reviewer, date, and source/provider versions above.
2. Verify each case's declared source context against the original source where available; record unavailable provenance without treating it as verified.
3. Annotate phones and variants, phone kinds/features, pronunciation-backed syllables, alignment paths, reviewed findings/spans, category evidence completeness, uncertainty, and rationale in the workbook.
4. Obtain second review for disputes/high-impact decisions. Track each case in the manifest; keep unresolved cases pending/disputed.
5. Validate integrity and create a distinct versioned reviewed dataset only from adjudicated, evidence-complete rows. Do not edit the source seed or use HOLD cases before rule/configuration freeze.

See `planning/31-review-set-annotation-protocol.md`, `planning/34-annotation-workbook.md`, and `planning/44-annotation-reconciliation-and-integrity.md` for detailed procedures.
