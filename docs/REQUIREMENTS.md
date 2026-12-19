# Versioned requirements · Sprint 3.1

Run the following from the repository root with Python 3.11 or newer.

```powershell
python -m cell_signaling.requirement_demo
python -m unittest cell_signaling.test_requirements -v
python -m unittest discover -s cell_signaling
```

## One obligation per record

A requirement declares an expected condition for a scoped population. A control
reference identifies a mechanism intended to maintain it. Evidence types describe
what a later evaluator will need. Neither a reference nor a valid definition
establishes that a control operated successfully.

Represent compound clauses as separate requirements with distinct IDs and a
shared citation. For example, an assigned owner and an eligible owner require
P01 and P02 records. The Phase 2 qualified assignment evaluator continues to
compose those judgments under its existing input contract.

## Contract

Construct `Requirement(definition, document_bytes)` with a JSON-compatible dict
and the exact UTF-8 text snapshot. The demo prints a complete candidate definition.
The definition contains the following fields.

| Fields | Meaning |
| --- | --- |
| schema, catalog | Fixed contract identifiers requirement-1 and patterns-1 |
| organization, id | Stable obligation identity inside an organization |
| revision, previous, effective_at | Positive sequence starting at 1, prior fingerprint or null for the first revision, offset-aware timestamp |
| source | Document name, version, section, exact quote and SHA-256 of the supplied UTF-8 bytes |
| scope | Subject type, namespace and population identifier |
| responsible_cell | Registered cell responsible for the condition |
| statement, rationale | Atomic obligation and why the interpretation was selected |
| pattern, parameters | One versioned pattern and its complete parameter object |
| evidence_types, controls | Nonempty evidence type list and zero or more control references |

The constructor checks the source digest and verbatim quotation anywhere in the
text. The section label, provenance, interpretation and population membership
still require independent validation. For PDFs or Word files the caller must
supply a reviewed text snapshot. Its digest covers those bytes only.

`body` returns a detached copy. `record()` produces a draft governance record.
Sorting control and evidence type lists makes their ordering insignificant.
The fingerprint covers all definition fields. `workflow_key(subject_id)` binds
organization, typed subject, namespace and requirement ID. A change of population
requires renewed applicability analysis even when the workflow key stays stable.

## Pattern catalog

The authoritative field types and allowed values live in
`cell_signaling/policy_patterns.py`. Test fixtures exercise all 15 contracts.
Durations require a positive integer amount and a unit of hour, day, month or year.

| ID | Pattern | Parameters |
| --- | --- | --- |
| P01 | Assignment | Responsibility, quantifier |
| P02 | Eligibility | Responsibility, criterion, criterion version, definition fingerprint, quantifier |
| P03 | Frequency | Activity, minimum count, calendar or rolling window, anchor, duration |
| P04 | Timeliness | Start and end events, duration |
| P05 | Approval | Activity, authority, before or after |
| P06 | Separation of duties | Two distinct roles |
| P07 | Completeness | Inventory and independent reference population identifiers |
| P08 | Retention | Record type, start event, minimum or maximum bound, duration |
| P09 | Threshold | Metric, comparison operator, decimal string, unit |
| P10 | Exception | Authority, covered requirement, whether expiry is required |
| P11 | Prohibition | Prohibited activity |
| P12 | Dependency | Activity and prerequisite |
| P13 | Classification | Taxonomy, version, category |
| P14 | Conditional applicability | Attribute, equality or inequality, expected value, target requirement |
| P15 | Notification | Trigger, recipient, duration |

## Review and change control

Use `effective_revision(history, as_of)` on a complete ordered chain. It checks
adjacent revisions, predecessor fingerprints and increasing effective times.
It returns None before the first effective date. The caller must supply the
authoritative history. Two independently supplied forks cannot be detected
without a shared registry.

Use `revision_changes(before, after)` to identify fields for reassessment.
Use `review_applies(selected, review, as_of)` separately with the current trusted
decision. A matching approval requires the exact fingerprint, Governance cell,
named actor, rationale and applicable timestamps. The function assumes trusted
inputs and does not authenticate reviewers, check for later revocations or
authorize execution. A new revision requires its own review.

Sprint 3.1 introduces no database migrations, live approvals, document parser,
AI calls or new policy judgments. Pattern evaluation, cross-record reference
resolution and fleet orchestration remain separate implementation work.
