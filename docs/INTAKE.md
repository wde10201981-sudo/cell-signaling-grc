# Synthetic intake — bounded CSV adapter

Run `python -m cell_signaling.intake_demo` for the 14-asset comparison.
Run `python -m cell_signaling.intake_demo --json` for the complete audit output.
Run `python -m unittest discover -s cell_signaling -v` for offline tests.
No model, network service or system clock is used by intake. The default commands do not write files.

## Inputs and trust

The three `examples/intake_v1/exports/*.csv` schemas are supported. Original file text, row fields, source row IDs and timestamps are retained unchanged in output. Exported trust-looking fields are retained only as raw data and never grant permissions. Different asset IDs remain separate even if names match.

`reviewer/decisions.json` is supplied separately as a trusted operator input. It is not inferred from exports, and an editable JSON file is not an authenticated approval mechanism. The adapter supports this exercise's decision vocabulary only; arbitrary decision prose is not interpreted. D2 is checked for the explicit source designations and identity permission, rather than granting authority merely because an ID named D2 exists. D5 grants review only on an exact SHA-256 file match. Missing review decisions or mismatched hashes do not grant review. The source note is retained as ignored text and never becomes evidence; removing it changes audit presence only, not packets, assessment results or links.

D8 supplies the fixed 18:00 UTC assessment instant and explicitly supersedes D6's as-of field only. D6 supplies blank-end validity through 2027-03-01T18:00:00Z. Original end dates are retained and used. D9 supplies synthetic receipt timestamps from the raw export/snapshot fields. Derived receipt and validity values include decision references. Future, expired and unreviewed rows remain in the audit record and cannot establish current support.

D3 confirms one scoped source-row identity; names/emails alone never link people. D4 supplies complete ownership only for A-014; no organization-wide completeness is asserted. D7 defines eligibility and must agree exactly with `rule.json`, whose existing stored fingerprint is checked and copied into eligibility evidence. Intake never restamps a changed rule or modifies the demo rule.

## Outputs and conflict handling

Output includes `raw_exports`, `records`, `source_hashes`, `file_review`, decision and rule snapshots, `derived_value_decisions`, the normalized evaluator `packet`, the original `evaluator_result`, and per-asset final outcomes and links. Links identify deterministic ID matching, unresolved interpretation (`needs_ai`, never invoked), and operator decisions. Scoped confirmations stay operator decisions, even when their application is repeatable.

Assignment conflicts and unknown assigned-party IDs are reported by the unchanged evaluator. Current directory disagreements are an intake `needs_review` hold: incompatible affiliations are preserved, not fabricated into opposite eligible/ineligible assertions. The final report exposes the evaluator result and the hold separately. In particular A-007's missing eligibility interpretation does not erase its source disagreement. Reviewed does not mean correct or conflict-free.

The mapper never reads the answer key. Only tests and the demo comparator read it after mapping. The key is unchanged, including its original noon evaluation timestamp and older decisions-file hash; these are historical metadata, not a runtime grant or silently updated approval. The timing check explains why its 14 expected labels remain applicable at 18:00. New outcomes must not be forced by changing the key.

## Limits

This is a synthetic schema-specific intake implementation, not a general customer-export importer. It does not authenticate decision makers or sources, resolve fuzzy identity or source conflicts, parse arbitrary policies, accept unsupported statuses as established facts, infer missing populations, certify compliance, approve delivery or update customer systems. It neither proves source truth nor demonstrates AI capability. Approval revocation and production authorization remain separate work.
