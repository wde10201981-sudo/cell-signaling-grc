# Responsibility assignment pattern 0.1

This backend addition evaluates **reviewed structured assignment assertions**. It does not ask AI to guess compliance, change the frozen AI experiments, or claim to validate source truth. No Ollama server is needed.

```powershell
git pull --ff-only
python -m unittest discover -s cell_signaling -v
python -m cell_signaling.assignment_demo
```

The default synthetic example prints:
- AWS/A: supported (group assignment)
- AWS/B: gap (explicit authoritative unassigned record)
- AWS/C: not_established (missing evidence)
- AWS/D: needs_review (assigned versus unassigned)
- ONPREM/A: not_established (AWS evidence cannot transfer)
- Inventory complete: False; full coverage supported: False.

Use `--rule path.json --input path.json` for another normalized packet. Use `--output new-file.json` to retain a full draft snapshot; existing files are not overwritten. Malformed input exits nonzero with a processing error and no coverage decision. The example files define the exact accepted JSON fields.

## Requirement as data

`examples/account_responsibility_rule.json` contains the clause, section, uploaded-document hash, responsibility type and pattern version. It is a **draft** interpretation of an unadopted template with blank policy authority/version fields. The source document is not redistributed. The code applies a generic required-responsibility pattern; customer prose is not embedded in Python. Another assignment requirement may reuse the pattern only after scope and interpretation review.

The policy requires an employee **or group** responsible for account management. It permits multiple parties and does not only cover active or privileged accounts. An application owner is not automatically an account-management assignee. This test establishes assignment, not effective performance.

## Boundary and data contract

Input organization is fixed. Account keys include system and account ID. Evidence is scoped to the same key and responsibility. Parties resolve through the supplied organization-specific directory snapshot. Each evidence record retains source reference, revision, original text, exact quote, received time, explicit applicability interval and withdrawal state. Dates require time zones; intervals are start-inclusive/end-exclusive.

`reviewed` means the structured assertion and mapping were reviewed upstream. `authoritative` means the upstream source-selection process established that this source can establish absence. These are trusted intake assertions, **not authentication or authorization controls**. Boolean values cannot prove the review occurred. Original text is not executed. Exact quote matching does not prove semantic correctness. Future work must authenticate the intake/review process and validate source truth.

`valid_until` expresses upstream evidence admissibility, not a new policy deadline. No freshness duration is invented. Source precedence and historical revision selection must be resolved before intake; duplicate IDs are rejected. Missing/withdrawn/expired/unreviewed evidence cannot support an assignment. Unknown parties require review. Explicit absent and assigned assertions require review, even if the negative source cannot independently establish a gap. Multiple valid assigned groups are not inherently contradictory.

Population completeness is an upstream assertion backed by a reconciliation reference and all expected systems. It is not independently proven by this evaluator. Do not mark it complete merely because an export finished. Every supplied account is evaluated; omissions outside an incomplete inventory block full coverage. Empty populations never produce a full-coverage pass. Counts and full-coverage support are conditional evidence conclusions, not compliance grades or risk priorities. Outcomes never authorize delivery.

## Cell framework integration

- identity_scope: account/system scope, party directory and inventory reconciliation.
- governance_obligations: versioned requirement record and interpretation.
- risk_controls: associated controls remain separately assessable; this test does not prove their effectiveness.
- evidence_assurance: reviewed source assertions, provenance and validity intervals.
- work_decisions: `assessment_record(rule, packet)` returns an existing `GRCRecord` containing a draft assessment.
- history_provenance: retained input snapshot, rule/input hash and assessment hash.

`is_current(result, rule, packet)` detects changed dependencies and altered results. A withdrawal or changed rule requires a new assessment; the previous snapshot remains intact. These are integrity/change checks, not tamper-resistant storage. The signal bus is not automatically wired to this pattern yet: callers must run the check and reassess when source-change signals arrive. No continuous monitoring or approved-delivery workflow is claimed.

## Tests and limits

Offline tests exercise absent versus missing evidence, scope isolation, groups/employees, conflicts, evidence withdrawal/expiry, invalid input, population completeness, snapshot integrity and cell-record compatibility. Authored assertions do not evaluate AI extraction accuracy. This is a draft backend building block, not a customer-ready policy engine. Next: review interpretation, then introduce a small varied requirement batch and a separately evaluated extraction/mapping adapter. Do not force qualitative requirements into this pattern.
