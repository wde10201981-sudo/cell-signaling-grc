# Independent policy assessments

Use a fresh file in PowerShell. The full exercise needs roughly 500 MiB for the
database plus space for SQLite transactions. For a quick trial omit --database
and use --assets 10. The demo refuses to overwrite an existing file.

```powershell
python -m cell_signaling.portfolio_demo --assets 10000 --database local-output/portfolio.sqlite
python -m unittest discover -s cell_signaling
```

Each synthetic asset receives P01 through P09 and P13. Seven requirements
have support. P03 has a complete calendar period with no review. P05 lacks
a complete approval register. P09 has incompatible threshold assessments.
These three open independent cases. The aggregate reflects deliberately
constructed inputs. It is not a risk score or a population completeness claim.

## Read persisted results

```python
from contextlib import closing
from cell_signaling.portfolio import Portfolio

with closing(Portfolio('local-output/portfolio.sqlite')) as p:
    for row in p.asset('DEMO', 'demo', 'information_asset', 'ASSET-000000'):
        last = p.history(row['key'])[-1]
        print(row['requirement'], row['outcome'], last['state']['status'])
```

## Lifecycle

- Seed new (Requirement, subject ID, evidence list) tuples atomically. The
  caller selects applicable requirements. A duplicate or invalid row rolls
  back the batch. Source text is retained locally for closure checks.
- Use requirement.workflow_key(subject) for each stream. It includes the
  organization, namespace, subject type, subject ID and requirement ID. The
  definition fingerprint is pinned at intake. Revisions require a future
  migration. Evidence IDs are scoped to a workflow.
- Call schedule(key, next_at, 'Assurance') to set a one-time reminder.
  due(as_of) lists due keys. A new observation at or after the due time
  consumes that reminder. The caller runs checks and schedules the next one.
- Call report(key, at, 'Operations', note) on open work. Call
  observe(requirement, subject, evidence, at, 'Assurance') with the complete
  replacement snapshot. Verification requires new evidence IDs and records
  received and valid starting after the previous event. Other observations
  cannot close work. Unsupported recovery reopens the case.
- Call approve(key, at, 'Governance', note) after verification. The evaluator
  reruns on the saved evidence and source at closure. Changed findings or
  expired proof block closure. A later deviation starts another cycle.
  escalate(key, at, 'Assurance') flags overdue open work once per deadline.
  The exercise uses the previous seven-day default.
- See test_portfolio_qa.py for runnable independent recovery examples.
  P14 not_applicable leaves the condition under monitoring. It never resolves
  another requirement automatically.

The journal checks per-stream history when read. The projection supplies
summary counts. SQLite is unencrypted and the application trusts supplied
identities, timestamps and reviewed evidence. Use synthetic data. This
standalone component has no background service, fleet signal delivery,
dashboard integration or production approval authority.
