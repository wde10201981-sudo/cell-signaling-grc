# Policy section extraction

From the repository root, use Python 3.11+ and try the authored example first.

```powershell
python -m cell_signaling.policy_extraction
python -m unittest discover -s cell_signaling
```

For live inference follow [local setup](LOCAL-AI.md). The existing adapter
requires local qwen3:8b weights. An interactive Ollama chat is unnecessary.
With the server running, use a second PowerShell window.

```powershell
ollama list
python -m cell_signaling.policy_extraction --run --output local-output/qwen-policy.json
Get-Content local-output/qwen-policy.json -Raw
```

Start with synthetic text. For custom input copy examples/policy_section.json
and edit its metadata to match one UTF-8 plain text section. Use a new output
name for every run. Keep sensitive material out of the repository and console.

```powershell
python -m cell_signaling.policy_extraction --run --input local-output/section.txt --metadata local-output/section.json --output local-output/review.json
```

The client calls loopback Ollama. Check server logging and local data handling
before using authorized material. Output contains source text and is unencrypted.
Each run uses a source snapshot up to 4000 bytes and at most twelve proposals.
The model context limit can require smaller sections. No PDF or DOCX parsing.

One call extracts atomic clauses and exact quotations, then a call per clause
suggests typed parameters, evidence, cell and dependencies. A separate request
to the same model challenges the proposals against the text. The roles share
model biases. Agreement cannot demonstrate completeness. Invalid contracts
stop the run. Disagreement, reported omissions, unresolved language and empty
results require follow-up. Check every quote, condition, exception, authority,
scope and cross-reference manually, including any missing context outside the
section. The digest covers the supplied section bytes only. Metadata is trusted.

IDs are provisional, revision 1. Map to stable IDs and validate revision history
before downstream use. Suggested links are never activated. No approvals,
portfolio writes or impact graph changes occur. Offline fixtures exercise
software behavior only and supply no evidence of live model accuracy.

## Sprint 3.5.1 · Semantic review

Sprint 3.5.1 produced extraction-5. Each interpreted candidate receives a
separate challenger request in addition to the section challenge. These share
the same model. Each candidate includes an actor excerpt or null, optional
supporting evidence, typed dependency suggestions, validation issues, a
semantic fingerprint and a challenge. The original requirement fingerprint
covers only the definition. Actor and proposed links are advisory metadata
and do not alter operational evaluation.

The draft evidence vocabulary in semantic_rules.py distinguishes mandatory
definition evidence from optional supporting context. For instance a review
schedule can support a review but cannot replace the completion log. A
notification requires an explicit actor for review. Prerequisite and trigger
links need explicit source wording. English-language checks cover simple
numeric intervals and approval ordering. These conservative rules may flag
valid alternatives and miss implicit or ambiguous obligations.

### Local synthetic benchmark

With Ollama running, from the project directory run

```powershell
python -m cell_signaling.semantic_benchmark --run
```

Use --limit 1 for a smoke test. Each run creates a timestamped folder under
local-output with per-case JSON and summary.json after final model verification.
The 25 synthetic sections contain 31 reference obligations. The answer key
is withheld from model calls. Field matches require one-to-one pattern matches,
the annotated parameter subset and exact actor text or null. Recall divides
matches by reference obligations. Precision divides by returned candidates.
Failed cases count as missed obligations. Exact case rate requires no missing,
extra or mismatched candidates. Check failures and follow-up counts separately.
A field match does not certify evidence quality, wording, links or challenge
accuracy. Inspect the individual reports. This is a development corpus, not
an independent certification. No production decisions or graph updates occur.

## Sprint 3.5.2 · Extraction 6

The CLI separates subject, obligation_actor (also actor for scoring), actor_status,
required_role and proposed_responsible_cell. An explicit actor is a proposed
quotation, still subject to expert review. Narrow English rules recognize
unstated performers, frequency windows, percent thresholds and exception IDs.
Inspect original_actor and original_parameters when rules change a proposal.
These cues can miss exceptions and unusual phrasing. Section and candidate
reviews see the corrections. Observations, warnings and questions are advisory.
Blocking findings, disagreement, uncertainty or validation issues require
follow-up. Delivery remains disabled even with agreement.

The relationship pass starts empty and uses cited language and parameters.
A duty may point to a prerequisite (requires), subsequent event (precedes),
trigger (triggered_by) or referenced requirement (applies_to). Explicit
implemented_by, supported_by, accountable_to and related_to references use
simple uppercase identifiers with numeric suffixes. All links are suggestions.

Run the original regression first, then development.

```powershell
python -m cell_signaling.semantic_benchmark --run
python -m cell_signaling.semantic_benchmark --run --suite development
```

The benchmark retries a reset once per chat after model verification. Other
chat errors end the case. Per-case attempts record logical call ID, attempt,
role, digest and outcome. Standalone extraction retains single-attempt chat.
Compare identical corpus hashes and model digests. Components count parameter
and actor matches among paired patterns only. Failed cases still reduce strict
recall. The 50 development and 100 reserved synthetic sections are template
variants. Keep --suite holdout unused during tuning. Seek independent review
of the reserved keys and test on independently authored policies before
drawing deployment conclusions.

## Sprint 3.5.3 · Extraction 7

Detection sees source text and the catalog. Interpretation sees one quoted
item, its pattern and routing options. Both omit section metadata. Section
review still sees the complete context. Narrow English rules recover named
performers and regulated subjects from quotations. An unsupported actor may
be null with ambiguous status, which requires follow-up even if the scoring
key expects null. Always inspect review status alongside the strict score.

A standalone exception with authorization and expiry can be consolidated
into P10. A date alone supplies no interval. Eligibility fingerprints must
occur in the quotation. Plain role assignments misclassified as eligibility
can be rerouted to P01. Other missing fingerprints require follow-up.
Inspect detection_corrections and original_* fields for changes. The catalog
supplies missing mandatory evidence types as requests for evidence. This
does not establish that records exist or that the requirement is satisfied.

The benchmark retries a chat reset or HTTP 500 once after checking model
identity. Failed cases retain unverified successful call outputs under
diagnostics for local debugging. These outputs receive no score and must
never be imported as approved requirements. Treat the files as sensitive.
The standalone extractor retains its single chat attempt policy.

Run the unchanged regression with `python -m cell_signaling.semantic_benchmark --run`.
Compare counts, HTTP errors, actor matches, validation issues and exact cases
with the previous run before moving to the development suite.

## Sprint 3.5.5 · Extraction 8

For simple terminal clauses, restore cited prerequisite capitalization and
trim expanded trigger wording to the quoted event. Inspect original_parameters
for the model proposal. Escalation assignment language can describe a required
role without naming a performer. A P04 proposal sharing a single calendar
recurrence citation with P03 is logged in detection_corrections and skipped
when the only timing cue besides frequency is the supported start anchor.
A distinct deadline remains eligible for review.

Benchmark chat calls now allow three attempts total for resets and HTTP 500,
with 0.5 and 1 second waits and model identity verification before retry.
Retries share a call ID. Failed cases still receive no credit. Standalone
chat behavior and the strict benchmark scoring rules are unchanged.

Run regression and development separately. Compare exact matches, outstanding
review issues and failed calls. Offline replay can only assess saved candidates.
