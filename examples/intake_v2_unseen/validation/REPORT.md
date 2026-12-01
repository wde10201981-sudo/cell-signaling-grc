# Unseen intake comparison — validation record status

Base evaluator/fixture baseline: `4e722315bced08423b7f611cedfdaadb1a4698cf`. Answer-key freeze: `171be47e875e2bb260e59988fa4d54678585ed0a`; frozen key SHA-256 remains `f97a27386e046e3a90c63f2b1ad8e6bc56e2c6b75fc65dc6df5d3c15ffe17541`.

## What this change updates

- `.gitattributes` now disables text conversion for all v2 `exports/`, `reviewer/` and `rule.json` files. The nested rules protect every fixture input whose bytes are hashed or covered by the unchanged-file check, including `reviewer/answer_key.json`. No fixture bytes, answer-key contents, or frozen digest were changed. The existing v1 rule is unchanged.
- `verify_unseen.py` hashes the answer-key file bytes directly from its path rather than looking for the answer key in its export/reviewer-input hash mapping. It compares those bytes to the frozen SHA-256, while its ordinary before/after hashes still cover all `exports/`, all `reviewer/` files and `rule.json`.
- The verifier’s five frozen variants are aligned with the intake implementation: changed malformed export bytes must report structured hash mismatch and parse diagnostics, suppress assessment rows, and give CLI exit 2; CRLF conversion must report the affected hash mismatches and exit 2; the missing timestamp may raise `ContractError`, which matches expected `ValueError` because it is a subclass; and the note-removal and scoped-confirmation variants check their expected behavior.
- `cell_signaling/test_intake_integrity_failure.py` now invokes the deterministic verifier and asserts all 15 answer-key asset outcomes and all five variants. It also checks the structured malformed-export result, CLI exit, and `ContractError`/`ValueError` relationship. The existing parse-only checks assert `input_invalid`, no mismatches, no packet/evaluator result, no asset rows, and CLI exit 1.
- `validation/comparison.json` is revised as a status-aware comparison record. Previously captured baseline outcomes remain labeled as prior recorded results; the changed-variant behavior is documented from code review rather than presented as a fresh run.

## Current verification status

**Updated in this commit:** verifier/test coverage and the validation records described above. No AI model calls are part of the verifier; it uses the deterministic intake adapter and disposable fixture copies only.

**Code-reviewed, not executed for this change:** the new integration test, the verifier, the tests, and exact-byte Git attributes. Therefore this record does not claim that the updated tests or replay passed locally or in GitHub Actions. Run `python -m unittest cell_signaling.test_intake_integrity_failure` and `python examples/intake_v2_unseen/verify_unseen.py` in a checkout to produce fresh local verification. No GitHub Actions result was obtained for this change.

**Historical evidence only:** the prior comparison recorded 15/15 baseline asset matches, 3/5 variants matching under the older verifier behavior, and an existing-suite run of 178 tests. Those results are not evidence that the revised verifier/test passed. The two variant discrepancies in that old capture are the malformed-byte diagnostic path and the strict exception-name comparison; the current code and new test cover both, but remain to be run.

## Expected behavior encoded by the current verifier

1. `changed_export_byte`: processing status `review_hash_mismatch`, structured hash mismatch and `csv_parse_or_contract` parse error, no evaluator result or asset rows, CLI exit 2.
2. `crlf_exports`: four exact-byte mismatch diagnostics, unusable assessment, CLI exit 2.
3. `missing_assignment_timestamp`: `ContractError` is accepted as the frozen expected `ValueError` family.
4. `remove_note`: packet, evaluator result, and asset outcomes remain unchanged.
5. `remove_scoped_confirmation`: IA-E53 becomes `needs_review`.

These are code-level expectations, not fresh execution claims. The benchmark remains synthetic and does not establish source truth, independent human approval, AI quality, or production readiness.

Replay command: `python examples/intake_v2_unseen/verify_unseen.py`.
