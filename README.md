# Phonics Classifier

A reusable Python package component to be attached to and imported by the
Reading App. It identifies phonics patterns in expected English words supplied
after the app detects an actual reading error.

This is not a standalone product or service. It is developed in a separate,
technology-independent package so the Reading App can import and call it
directly. It does not provide its own web server, user interface, database,
passage comparison, or spacing normalization. The host app owns assessment
persistence and student identity.

## Project status

The package scaffold, public result model, input normalization, spelling
candidate scanner, internal evidence/provider contracts, generic rule-based
alignment search, one-word evidence collection, and evidence-backed
consonant-digraph, inflection, closed-compound, vowel-team, consonant-blend,
silent-letter, silent-e, CVC/CVCC, closed/open syllable, consonant-le,
multisyllabic, r-controlled vowel, diphthong, and irregular-word detector paths,
the generic category status mapper, and `analyze_word` / `analyze_assessment`
calls are in place. Concrete pronunciation, alignment, and lexical providers
remain unselected; categories requiring them return `unavailable` when no
provider is configured. See
[`ideation/PROGRESS.md`](ideation/PROGRESS.md) for the current phase and next
steps, and [`ideation/AGENT-GUIDE.md`](ideation/AGENT-GUIDE.md) for the ordered
development workflow.

## Public result model

The package exports `Category`, `Granularity`, `AnalysisStatus`, `WordStatus`,
`Span`, `Finding`, `CategoryResult`, `WordAnalysis`, `AssessmentAnalysis`, and
`AnalysisConfig`. The contract and examples are documented in
[`ideation/14-public-contract.md`](ideation/14-public-contract.md). The planned
entry points are `analyze_word(...)` and `analyze_assessment(...)`; detector
implementation is a later phase.

## Package development setup

Requires Python 3.10 or newer. From the repository root, install the package in
editable mode:

```powershell
python -m pip install -e .
```

The intended host-app integration is a normal Python import after the package
is made available to the Reading App environment (for example, through a
local/VCS dependency or the team's package distribution process; the exact
distribution method has not yet been selected):

```python
import phonics_classifier

print(phonics_classifier.__version__)
```

The final app integration calls the analysis functions from its existing
backend after passage comparison identifies an actual error. No separate
process or service is intended.

The package currently has no runtime dependencies. Add dependencies only after
the resource evaluation documented under `ideation/` justifies them.
