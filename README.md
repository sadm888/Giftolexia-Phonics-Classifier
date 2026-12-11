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
[`planning/PROGRESS.md`](planning/PROGRESS.md) for the current phase and next
steps, and [`planning/AGENT-GUIDE.md`](planning/AGENT-GUIDE.md) for the ordered
development workflow.

## Public result model

The package exports `Category`, `Granularity`, `AnalysisStatus`, `WordStatus`,
`Span`, `Finding`, `CategoryResult`, `WordAnalysis`, `AssessmentAnalysis`, and
`AnalysisConfig`. The contract and examples are documented in
[`planning/14-public-contract.md`](planning/14-public-contract.md). The
`analyze_word(...)` and `analyze_assessment(...)` entry points are implemented.
Detector paths for all 16 categories are connected to the public analysis flow,
but required evidence providers are not selected by default and review/provider
evaluation is still pending. See the progress guide for current implementation
and release-readiness status.

## Supplying evidence providers

Host-side adapters can implement the protocols and evidence records from the
public `phonics_classifier.providers` module. The package root also re-exports
these types for convenience. For example:

```python
from phonics_classifier import AnalysisProviders, Pronunciation
from phonics_classifier.providers import PronunciationProvider


class MyPronunciations:
    provider_id = "my-lexicon-v1"

    def pronunciations(self, word: str, *, profile: str | None = None):
        # Return all available variants for this case-folded lookup form.
        return ()


providers = AnalysisProviders(pronunciation=MyPronunciations())
```

`PronunciationProvider` is a structural typing protocol; adapters do not need
to inherit from it. Other evidence types and provider contracts are listed in
[`planning/17-evidence-provider-contracts.md`](planning/17-evidence-provider-contracts.md).
No concrete provider is bundled or selected by this example.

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
the resource evaluation documented under `planning/` justifies them.
