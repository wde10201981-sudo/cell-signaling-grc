# Information ownership recovery

This local prototype follows one information asset under the draft qualified
assignment rule. Run from the repository root with Python 3.11 or newer.

```bash
python -m cell_signaling.homeostasis_demo --database local-output/ownership.sqlite
python -m unittest discover -s cell_signaling
```

Omit the database option for a disposable run. The CLI refuses to replace an
existing file. The simulated clock and all actors and records are synthetic.

| Event | Decision |
| --- | --- |
| Supported baseline | Begin monitoring with a complete single-asset inventory |
| Loss of support | Open work and send a linked assignment to Operations |
| Overdue work | Reviewer may escalate once after the seven-day deadline |
| Owner reports completion | Await independent assessment |
| Missing proof on first attempt | Reassign work with a new deadline in the same cycle |
| Fresh assignment and eligibility | Verify recovery |
| Approver records rationale | Recheck evidence at closure time, then close |
| Next observation | Resume monitoring or open another cycle |

## Caller contract

Use `OwnershipLoop(path, rule, roles)` from `cell_signaling.homeostasis`.
The demo shows each call. Use one database per asset and rule. Reopen with the
same rule and roles, inspect `history()`, then continue. Call `close()` to release
the database. Only `close_case` records an approval. After a concurrent update,
reopen and review the changed history before deciding again.

Each observation supplies a complete replacement snapshot for the monitored
scope. Include all applicable assertions, including conflicts. A reviewer calls
`observe` with an evaluation time later than the last event. Missing support,
conflicts and gaps open investigation work with distinct assessment outcomes.
A loss of support does not itself establish a policy violation. Open work
requires an owner report before the next verification attempt. Escalation,
observations and decisions are explicit calls. There is no background scheduler.

For recovery, use new evidence IDs throughout the packet. Cited records must
be received and become valid strictly after the report, or after the previous
verification when refreshing proof. Those timestamps approximate freshness.
There is no independently verified observation timestamp. A rejected input
does not advance history. Valid but unsupported reassessments reopen work.
Submit any changed evidence before approving. Closure reruns the stored packet
at approval time and rejects changed assessment rows or lost support. It cannot
discover external withdrawals on its own.

## Boundaries

The SQLite journal persists accepted transitions, notes, full assessment
snapshots and local signal deliveries atomically. It checks a hash chain and
head for corruption. It is unencrypted and cannot defend against replacement
by a privileged writer. Use synthetic data only. Each read checks the stream
from the start. This storage design targets small exercises.

Role separation assumes trusted caller-provided names and timestamps. Signals
are in-process. There is no authentication, external delivery, actual asset
modification, production approval or AI decision authority. The deadline is
an exercise default. Approval closes a local case only. Assessments retain
their draft status. No enterprise-wide compliance conclusion follows.
