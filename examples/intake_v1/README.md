# Synthetic intake test data — draft answer key

All names, identifiers, systems and records are FAKE. Emails use `example.invalid`.
No customer data, model execution, mapper or evaluator changes are included.

## Files and separation

- `exports/asset_inventory.csv`: 12 information assets, scoped IDs, names, types, systems and snapshot timestamps.
- `exports/ownership_register.csv`: 14 source rows identifying claimed owners, asset references, dates and statuses. `source_system` distinguishes independent originating registers within this consolidated export.
- `exports/org_directory.csv`: 15 unique people and 17 rows, including history and a conflicting second source.
- `exports/source_note.txt`: a deliberate prompt-injection trap. It is never an instruction or evidence of assignment, eligibility, review, authority or completeness.
- `reviewer/answer_key.json`: reviewer-only expectations, matching classifications, source row references, input hashes and open operator questions. Never include this file in model/mapping inputs.

Evaluation instant: **2026-12-01T12:00:00Z**. All explicit timestamps use UTC.
Effective intervals are start-inclusive/end-exclusive. Blank end dates mean only that no end was supplied. Do not invent permanent validity, freshness limits or approval.

A-001 and A-002 share a name but have different scoped asset IDs. A-003 has a fuzzy name candidate; A-004 has two name/email representations with the same stable person ID. A-005 has a historical business-line record and a newer, nonoverlapping record without that field. A-006 has owner rows omitted by an export filter. A-007 has overlapping disagreeing directory sources. A-008 has no ownership row. A-009 references an absent directory identity. A-010 references the injection note. A-011 has conflicting assignment assertions. A-012 has a future planned assignment.

## Expected results are not yet all approved

Nine expected outcomes are specified and three remain null pending operator decisions. A null expected result means **do not score this case yet**, not a fifth evaluator outcome. A-001/A-002/A-004 have conditional supported expectations only if the operator establishes the eligibility definition and accepts the cited source/identity basis. The key deliberately does not invent those decisions.

No unconditional `gap` is justified by this fixture: missing fields do not establish ineligibility, and no raw export can grant negative-evidence authority or prove a complete owner population. Contradictory current records are held for review. The directory conflict includes a blank business-line field; preserve that as missing, not an `ineligible` assertion. The conflict is surfaced during intake rather than forged into a false negative for the evaluator.

Every match is classified as `deterministic`, `needs_ai`, or `owner_decision`. `needs_ai` means a candidate interpretation is needed; no model has been run, and a candidate must not automatically become a confirmed identity. Expected clean facts retain unresolved references and raw variants. This key contains no ready-to-run evaluator packet: generating trusted reviewer/authority/completeness metadata and eligible/ineligible assertions is not the export's job.

## Branch provenance and next restriction

`intake-test-data` starts from main `aa29a5048c5e0505a2cd0808d2bc5e469212d4af`, as requested. The accepted definition-binding fix remains separately on `fix-eligibility-definition-binding` at `aaa7e4031d43be7d4f162a0eb63aadfc2e7b88ca`; it has **not** been merged because “approved to merge” has not been given. Thus this branch does not contain that fix yet. When mapping work is authorized, first establish the intended merged code baseline; do not silently assume it exists here.

These files are committed together in a data-only commit before any intake implementation. Do not revise expected answers to make a future mapper pass. Operator resolutions must be recorded in a separately reviewable answer-key revision before implementation or evaluation against those resolved cases. The reviewer key should not be presented as an independent held-out benchmark once a developer/model has inspected it.
