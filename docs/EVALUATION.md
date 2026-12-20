# Deterministic evaluation · Sprint 3.2

Run from the repository root using Python 3.11 or later.

```powershell
python -m cell_signaling.policy_demo
python -m unittest discover -s cell_signaling
```

The [pattern parameters](../examples/pattern_parameters.json) and the three
judge modules' examples() functions provide synthetic inputs. The demo builds
a separate definition and one supporting bundle for each pattern.

```python
from cell_signaling.policy_demo import cases, AS_OF
from cell_signaling.policy_evaluation import evaluate

requirement, bundle = next(cases())
result = evaluate(requirement, 'A', [bundle], AS_OF)
print(result['outcome'], result['findings'])
```

## Evidence boundary

Callers select the applicable revision and supply complete, normalized accounts
of the same subject and assessment instance. Each bundle includes a unique id,
the requirement fingerprint, workflow key, source references keyed by required
evidence types, reviewed and authoritative flags, withdrawal flag, receipt time,
inclusive validity start, exclusive end and pattern facts. All timestamps need
offsets. Complete means the source covers the whole relevant observation window
or register. The caller must establish this independently and end validity when
a snapshot stops supporting that claim. No raw source authentication occurs.

The evaluator rejects duplicate IDs and malformed inputs. Excluded bundles have
recorded reasons. Independent accounts are evaluated separately. Opposing
conclusions or explicit conflicts require review. Inconclusive accounts do not
outvote decisive evidence. Matching outcomes can still conceal differences in
the underlying facts. Inspect individual findings and the full snapshot.
A definition review only annotates the draft. No action, approval or closure
is issued. Hashes allow comparison of snapshots and decisions.

## Interpretation choices

- P01 and P02 check counts and eligibility separately. The caller supplies the
  assigned population. The original qualified ownership evaluator remains intact.
- P03 checks the last closed UTC calendar window, inclusive start and exclusive
  end, aligned from January 1 1970, or a rolling window excluding the start
  and including the assessment instant. No full window under the revision means
  insufficient evidence. Identical completion instants are rejected.
- P04 and P15 accept completion at the deadline. P08 treats the end as deletion.
  Month and year offsets clamp to the last valid day. Open retention checks
  describe the state as of the assessment.
- P05 requires strict ordering. P06 compares canonical, case-sensitive identities.
- P07 compares known members against the inventory. P09 uses decimal strings
  and matching units. P10 checks exception authority and exclusive expiration
  without suppressing a finding on the referenced obligation.
- P11 requires complete observation to establish absence. P12 checks prior
  prerequisite success. P13 compares the specified taxonomy and classification.
- P14 supported means the condition applies. A false condition yields
  not_applicable. Evaluate the target separately.

Fleet persistence and automatic multi-requirement workflows remain separate.
