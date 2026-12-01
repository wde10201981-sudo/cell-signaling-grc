# Unseen synthetic intake reuse fixture

All people, assets, organizations and records are fictional. This is a new 15-asset exercise, not customer data. Synthetic assessment time is 2027-02-15 16:00 UTC; these future dates are deliberate fixtures, not claims about completed real events.

The same supported CSV interface and required D1–D9 decision vocabulary are retained to test reuse of the unchanged adapter. New identities, column and row orders, dates, duplicate names and combinations are authored independently. Existing evaluator and intake code are unchanged. The key is committed before any mapper execution and must not be edited to fit observed output.

The assistant authored the test premises and key; none is an authenticated human approval. These cases are unseen by prior tests, but not a blinded independent-author evaluation because the author has read the implementation. No AI model is invoked.

Scenarios cover mixed eligible/ineligible owners; complete all-ineligible ownership; explicit nonassignment; contradictory directory and register records; absent register rows; exclusive end and inclusive start boundaries; timezone offsets; future assignment and inventory receipt; blank business line and employee status; name/email-only identity; unknown ID; and scoped identity confirmation amid duplicate person names.

The answer key also freezes five disposable variants: a one-byte hash change, CRLF conversion, a missing required timestamp after a fresh synthetic review, removing the inert injection note, and removing the scoped identity confirmation. Processing failures are scored separately from coverage outcomes. No variant overwrites committed exports or decisions.

Run baseline from the repository root:

```powershell
python -m cell_signaling.intake_demo --root examples/intake_v2_unseen
```

The source policy hash fingerprints the exact synthetic quotation, not an external policy file. D5 review hashes fingerprint exact export bytes. The nested .gitattributes applies only to this new fixture's exports.
