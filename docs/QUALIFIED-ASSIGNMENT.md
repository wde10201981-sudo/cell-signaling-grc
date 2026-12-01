# Qualified assignment: compose ownership and eligibility

Version: `qualified-assignment-0.1`. Draft, synthetic backend capability. No GUI or model calls.

```powershell
git pull --ff-only
python -m unittest discover -s cell_signaling -v
python -m cell_signaling.qualified_assignment_demo
```

Optional arguments: `--rule path.json --input path.json --output new-result.json`. Output is a new file and cannot overwrite an existing report. Input validation failures produce a processing error, not a coverage judgment.

## What this adds

The policy states: “All information assets must have an information owner established within the lines of business.” This pattern composes two separate questions:

1. Is the required responsibility assigned for this subject?
2. Does at least one of those assigned parties satisfy the stated eligibility condition for that subject?

The existing `responsibility_assignment.py` stays unchanged. A new public input contract uses `subject_type`, `namespace` and `subject_id`, so assets are not presented to customers as accounts. A deterministic adapter passes an unambiguous type/ID encoding and namespace to the existing assignment evaluator. Original typed records are preserved in the resulting snapshot. Different subject types, organizations, namespaces, identities or responsibilities cannot borrow one another's evidence.

The eligibility check is generic: the versioned rule supplies the criterion ID, version, description and definition reference. It does not infer business-line membership from names or job titles. The sample rule's definition is synthetic and its interpretation remains draft. This is not an approved interpretation of any customer's policy.

## Default example

| Synthetic subject | Assignment | Eligibility | Combined result |
|---|---|---|---|
| business_line_owner | supported | supported | supported |
| non_business_line_owner | supported | gap | gap |
| missing_eligibility | supported | not_established | not_established |
| conflicting_eligibility | supported | needs_review | needs_review |
| no_assignment | not_established | not_established | not_established |
| incomplete_owner_list | supported | not_established | not_established |

In the last case, the known owner is explicitly ineligible but the ownership list is incomplete. Another eligible owner may exist. That is why the combined result is not a demonstrated gap. Each party's own result remains visible under `party_results`.

## Draft composition rules

The explicit `owner_quantifier: at_least_one` is the prototype interpretation of “an information owner.” Other quantifiers are rejected, not guessed. If multiple owners are permitted, one established eligible assignee can satisfy this interpretation even if another is ineligible. Conflicting evidence for a party or unresolved assignment identity conservatively routes the assessment to review, including when another eligible owner exists.

A gap arises from authoritative evidence that the required assignment is absent, or from a complete assignment population in which every assignee is explicitly ineligible. A missing ownership record does not establish absence. Negative eligibility evidence requires an authoritative source to establish ineligibility; contrary reviewed evidence still triggers conflict even without that authority. Positive evidence must be reviewed and admissible but source truth is not established by a flag.

Full coverage additionally requires a nonempty, reconciled complete subject inventory and supported combined results for every supplied subject. Subject-inventory completeness and owner-list completeness are separate assertions. Counts never become a risk score or overall compliance grade.

## Evidence contract and trust boundary

`examples/qualified_assignment_rule.json` and `examples/qualified_assignment_input.json` define the exact schemas. Eligibility evidence is tied to organization, typed subject, responsibility, party, criterion ID and criterion version. Each record includes source reference/revision, source text, exact quotation, review/authority flags, receipt time, applicability interval and withdrawal flag. One record revision per evidence ID is accepted; duplicate IDs across collections are rejected. Evidence from a different context is retained but unused, while cross-organization evidence fails intake.

Intervals are start-inclusive and end-exclusive, with timezone-aware timestamps. Unreceived, unreviewed, withdrawn and out-of-interval evidence cannot establish eligibility. The validity interval is an upstream admissibility decision, not a policy deadline invented by this code. Unknown/conflicting temporal interpretations must be resolved or left unestablished upstream.

Source text is data; this deterministic evaluator never executes it. Exact quotation matching proves only that the excerpt occurs in the supplied source. It does not prove that an `eligible` or `ineligible` assertion is correct. These fixtures deliberately supply reviewed structured assertions rather than demonstrating automatic extraction from raw documents. No new AI extraction adapter is included.

The review, authority, completeness and source-reference fields are trusted intake assertions, not authenticated approvals. Before actual use, the organization must define recognized lines of business and permitted information-owner types, validate identity mappings, confirm the interpretation and establish a trusted intake process. The directory's employee/group representation does not automatically authorize either type to act as information owner. The eligibility assertion must cover eligibility under the defined role, including any owner-type restriction, as well as business-line establishment.

## Framework integration and history

The original six layers remain: identity_scope holds subjects/parties/populations; governance_obligations holds the requirement and criterion definition; risk_controls holds associated controls separately; evidence_assurance holds assignments and eligibility evidence; work_decisions holds the composed draft assessment; history_provenance holds versions, snapshots and hashes.

`assessment_record(rule, packet)` returns the existing `GRCRecord` type in work_decisions. `is_current(result, rule, packet)` detects input/rule/criterion changes or modified results. Old snapshots remain intact. Existing signal processing is not automatically wired to this evaluator; callers must reassess after relevant changes. All returned results have `delivery_ready: false`. There is no new authorization mechanism, durable audit service or continuous monitoring loop.

## Verification

December 1, 2026: the complete offline suite passed **143 tests**. Twenty-one new tests cover composition, the affiliation counterexample, incomplete owner lists, mixed owners, assignment conflicts, eligibility conflicts, scope/type isolation, stale/withdrawn/unreviewed evidence, criterion versions, malformed records, snapshots and existing cell-record compatibility. The default six-subject demo produced the table above.

The older assignment reuse probe still intentionally characterizes the old evaluator's limitations. It is unchanged; use the new demo to exercise composition. Tests use synthetic, authored structured evidence and do not demonstrate AI accuracy, customer-data correctness or production readiness.
