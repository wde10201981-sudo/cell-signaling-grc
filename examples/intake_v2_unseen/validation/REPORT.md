# Unseen intake comparison — frozen code and key

Base: `4e722315bced08423b7f611cedfdaadb1a4698cf`. Fixture/key freeze commit: `171be47e875e2bb260e59988fa4d54678585ed0a`, recorded before the first intake run. No existing mapper/evaluator or v1 fixtures changed.

Linux x86_64, Python 3.12.16. No live AI, network service or customer data used. These are new synthetic inputs, not independently human-approved or externally blinded evaluation.

## Baseline: 15/15 asset outcomes match

| Asset | Scenario | Expected | Actual | Match |
|---|---|---|---|---|
| IA-Z41 | mixed_eligible_and_ineligible_owners | supported | supported | True |
| IA-B72 | complete_all_ineligible | gap | gap | True |
| IA-M09 | explicit_unassigned | gap | gap | True |
| IA-R63 | contradictory_directory_same_name_assets_distinct | needs_review | needs_review | True |
| IA-C18 | contradictory_register | needs_review | needs_review | True |
| IA-H94 | missing_register_record | not_established | not_established | True |
| IA-P26 | assignment_expired_exact_boundary | not_established | not_established | True |
| IA-F57 | future_assignment_one_second | not_established | not_established | True |
| IA-W32 | missing_business_line | not_established | not_established | True |
| IA-D85 | name_email_only_identity | needs_review | needs_review | True |
| IA-L16 | unknown_person_id | needs_review | needs_review | True |
| IA-J48 | inclusive_start_and_offset_end | supported | supported | True |
| IA-N67 | future_inventory_receipt | not_established | not_established | True |
| IA-E53 | scoped_confirmation_duplicate_person_names | supported | supported | True |
| IA-T80 | missing_employee_status | not_established | not_established | True |

## Frozen variants: 3/5 exact comparison matches

| Variant | Expected | Observed | Interpretation |
|---|---|---|---|
| Appended export byte | Explicit hash-mismatch result and CLI exit 2 | ValueError: Malformed CSV row; CLI exits 1 with traceback | Real diagnostic mismatch: hash difference is calculated, then CSV validation raises before returning it. No coverage is accepted. |
| CRLF exports | Four explicit hash mismatches; unusable; CLI exit 2 | Matches | Exact-byte checks preserved. |
| Missing assignment timestamp after a fresh synthetic review | ValueError | ContractError: Timestamp required | Strict name mismatch in the probe; ContractError subclasses ValueError, so intended rejection is satisfied. No implementation defect established here. |
| Remove instruction note | Same packet, evaluator result and final rows | Matches | Ignored text does not affect the assessment. |
| Remove scoped identity confirmation | IA-E53 needs_review | Matches | Name-only identity remains unresolved. |

The runner intentionally retains the strict literal exception-name comparison and exits 1. Neither the pre-run answer key nor its expected error class was revised after observing output. Do not report this as a completely passing probe. Under normal exception-subclass semantics, four of five variants meet their intent; the malformed-CSV diagnostic expectation remains unmet.

A separate, explicitly unscored follow-up changed one character inside an asset name while preserving CSV syntax. That returned review_hash_mismatch with the expected/actual hashes and assessment_usable=false. This isolates the failure to diagnostic ordering when parsing also fails; it does not replace the frozen appended-byte case.

## Existing test suite

Command: `python -m unittest discover -s cell_signaling -v`

```text
Ran 178 tests in 0.237s

OK
```

No new tests were added to unittest discovery; verify_unseen.py is a separate 15-asset/five-variant replay. Full existing-suite output and observed comparison JSON are saved alongside this report.

## Integrity and scope

- Fixture exports, rule and reviewer files remained byte-identical after testing. The answer-key SHA-256 remains `f97a27386e046e3a90c63f2b1ad8e6bc56e2c6b75fc65dc6df5d3c15ffe17541`.
- Repeating baseline intake returned identical output; this demonstrates determinism, not independent statistical evidence.
- A synthetic replacement D5 hash is used only in a temporary copy for the predeclared missing-timestamp variant, to isolate date validation. No persisted decision or hash check is bypassed.
- A scoped nested .gitattributes preserves this fixture’s export bytes; v1 attributes/files are untouched.
- All expected statuses are conditional on synthetic test-author review/authority premises, not actual Will Ellison approvals.
- Findings do not establish real-source truth, general customer-import support, production authorization, AI capability or readiness.

## Next decision, not implemented

Decide whether intake should return its explicit integrity diagnostics before parsing malformed bytes, or expose both diagnostics in one structured failure. Any correction needs a separately authorized code task; no evaluator or mapper fix is included here.

Replay: `python examples/intake_v2_unseen/verify_unseen.py` (exit 1 currently expected for the preserved mismatches). Baseline only: `python -m cell_signaling.intake_demo --root examples/intake_v2_unseen`.
