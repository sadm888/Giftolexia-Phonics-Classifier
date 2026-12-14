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
candidate scanner, public provider contracts and evidence types, generic
rule-based alignment search, one-word evidence collection, and evidence-backed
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
`AnalysisProviders` checks each configured adapter's required callable method
when the bundle is constructed; it validates returned evidence later during
analysis.

For a small host-curated pronunciation table, the optional
`InMemoryPronunciationProvider` is available from `phonics_classifier.providers`.
It contains no bundled entries and returns every stored variant unless an
explicit profile is requested:

```python
from phonics_classifier import AnalysisProviders, Pronunciation
from phonics_classifier.providers import InMemoryPronunciationProvider

pronunciations = InMemoryPronunciationProvider({
    "ship": (
        Pronunciation(
            word="ship",
            phonemes=("SH", "IH", "P"),
            profile="example-profile",
            variant_id="example-profile-v1",
            source="host-reviewed-entry-001",
        ),
    ),
})
providers = AnalysisProviders(pronunciation=pronunciations)
```

The example entry is illustrative, not a project-approved pronunciation or
phoneme convention. Host data remains responsible for source and profile
accuracy; the adapter does not perform grapheme/phoneme alignment.

For host-curated lexical evidence, `InMemoryLexicalProvider` accepts
case-folded `LexicalEntry` records and returns `None` for a missing key. That
miss does not imply that a word is invalid, irregular, or a compound:

```python
from phonics_classifier import LexicalEntry
from phonics_classifier.providers import InMemoryLexicalProvider

lexicon = InMemoryLexicalProvider({
    "sunflower": LexicalEntry(word="sunflower", source="host-reviewed-lexicon-v1"),
})
```

`InMemoryMorphologyProvider` and `InMemoryCompoundProvider` also accept
host-reviewed candidate tuples. Since those records contain offsets into the
untouched input, their mappings use exact original spellings; differently
cased input does not reuse potentially misaligned spans. Neither adapter
bundles morphology or compound data.

`InMemorySilentEProvider`, `InMemoryRControlledProvider`,
`InMemoryDiphthongProvider`, and `InMemoryIrregularityProvider` serve
host-attested, variant-specific candidate records. They also key by exact
spelling. The detectors and pipeline still validate alignment, pronunciation,
and lexical ownership; these adapters only return stored records and bundle no
phonics rules or linguistic data.

For adapters that use explicit grapheme-to-phoneme rules, the reusable
alignment algorithm is available from `phonics_classifier.alignment`:

```python
from phonics_classifier.alignment import align_with_rules, normalize_word

result = align_with_rules(normalize_word(original_word), pronunciation, rules)
```

The adapter must provide a rule inventory whose phone labels match its
pronunciation source. The function returns all complete paths up to the
configured cap and reports truncation; it does not select a pronunciation or
ship default English rules.

## Provisional JSON mapping

Explicit versioned mapping helpers are available from
`phonics_classifier.serialization` (also re-exported at the package root):

```python
from phonics_classifier import analysis_from_json, analysis_to_json

payload = analysis_to_json(result)
restored_result = analysis_from_json(payload)
```

The current v1 envelope is provisional and awaits host-team approval before
use for persistence or transport. See
[`planning/41-json-serialization-contract.md`](planning/41-json-serialization-contract.md)
for field and compatibility rules.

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

[`examples/reading_app_adapter.py`](examples/reading_app_adapter.py) is a
copyable in-process adapter example. It keeps host record keys outside the
classifier call while preserving result order, including when expected words
repeat. It uses no configured pronunciation providers, so pronunciation-based
categories may be unavailable.

The package currently has no runtime dependencies. Add dependencies only after
the resource evaluation documented under `planning/` justifies them.

Run the dependency-free contract and evaluation-tool tests from the repository
root with:

```powershell
python -m unittest discover -s tests -t .
```
