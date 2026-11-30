# Reuse experiment: information-asset ownership

Baseline: `0b33148bcd322ebf1f2f20ee342d7d4c6281e93a`. Assignment evaluator 0.1 is unchanged and its normalized source hash is checked by the probe. These are authored offline characterization cases, not model evaluation or approved customer interpretations.

```powershell
python -m cell_signaling.check_assignment_reuse
```

## What we tested

The uploaded policy's Information Classification and Handling clause states:

> All information assets must have an information owner established within the lines of business.

We changed the requirement record's responsibility from account management to information ownership and supplied different synthetic subjects and assignments. No Python decision logic was changed. The legacy schema uses `accounts`, `account_id` and `system_id`; the probe maps an information-asset register and asset identifier into those fields explicitly for characterization only. This is not a production asset adapter or proof that account and information-asset scope are interchangeable.

Ten cases exercise assigned owner, missing evidence, explicit absence, conflicting evidence, wrong responsibility, wrong asset, withdrawn evidence, unresolved identity, an owner within a line of business and an owner explicitly outside it. The first eight check reusable assignment behavior. The last two deliberately isolate the additional policy condition.

## Result and counterexample

The assignment facet behaves consistently across the ten cases. However, both a business-line owner and an owner outside the lines of business produce `supported` for assignment. The current pattern does not read affiliation from prose or represent that condition in its schema. Therefore **changing only the requirement record is insufficient to assess the full second requirement**. Every probe row reports `whole_requirement: not_evaluated` so no full-policy result is implied.

Four offline tests also confirm that a native asset-shaped packet and additional business-line fields are rejected by the strict current contract rather than silently ignored. Passing these tests demonstrates the known boundary, not that the missing capability has been implemented.

## Executed checks

On November 30, 2026, `python -m unittest discover -s cell_signaling -v` ran 122 tests successfully. `python -m cell_signaling.check_assignment_reuse` matched all ten authored assignment-facet expectations and reported the full requirement as not evaluated. No local model or user GPU was used.

## Recommended next implementation

Keep the existing version stable. Introduce a versioned subject-neutral contract with explicit subject type, namespace and identifier. Preserve organization, scope, time and evidence provenance. Reuse the assignment decision logic and add a separately supported owner-eligibility condition. Model business-line affiliation as a dated, source-backed assertion; do not search for keywords or infer eligibility from job titles.

Before finalizing eligibility, clarify what qualifies as an information owner and which organizational units count as lines of business. The account clause explicitly permits employees or groups; the information-owner clause does not itself define permitted owner types. Do not silently copy that permission across requirements. The policy's executive-management responsibility for determining information owners is additional context, not a complete eligibility definition.

Compose facet conclusions only when all applicable conditions are evaluated. Assignment alone must never produce full coverage for a requirement that also imposes eligibility conditions. Preserve unknown, contradictory and out-of-date affiliation evidence distinctly. Inventory completeness remains necessary for an all-assets conclusion.

This experiment adds no AI calls, interface, new approval authority or continuous monitoring. It leaves all original assignment and AI probes unchanged.
