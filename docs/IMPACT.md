# Policy hierarchy and change impact

Run from the repository root with Python 3.11 or later.

```powershell
python -m cell_signaling.impact_demo
python -m unittest discover -s cell_signaling
```

The temporary example changes an annual privileged account review to quarterly.
Accounts A and B require reconsideration. A separate review on A stays outside
the report. The old supported judgments remain historical facts. The output
contains both definitions, changed fields, dependency paths, evidence references,
responsible cells and a reproducible report identifier.

## Using a portfolio

On a working copy of the Sprint 3.3 demo database, run the following Python.
The impact service creates two additional tables in that database.

```python
from contextlib import closing
from cell_signaling.portfolio import Portfolio
from cell_signaling.policy_impact import Impact

with closing(Portfolio('local-output/portfolio.sqlite')) as p:
    graph = Impact(p)
    graph.link('DEMO', ('policy', 'REVIEWS'), ('requirement', 'DEMO-P03'))
    report = graph.trace('DEMO', ('policy', 'REVIEWS'))
    print(report['assets'], len(report['candidates']), report['report_id'])
    assert graph.saved(report['report_id']) == report
```

Each link points from the change source to a potential dependent. ROUTES
in policy_impact.py lists valid type pairs. Repeated links are idempotent.
Use reviewed mappings for regulations, policies, standards, procedures,
executions, evidence, risks and actions. Each requirement reached adds its
current portfolio assessments and declared controls. A direct control query
also checks the current portfolio for requirements using that control.
A requirement change does not automatically spread to other requirements
sharing a control or asset. Add explicit requirement dependencies when needed.

Use graph.revision(before, after) for two consecutive Requirement objects.
Both old and new control references participate. Mismatched baseline
fingerprints, broken revision chains and exceeded traversal budgets abort
without saving partial results. The default limit counts 250,000 governance
nodes and workflow candidates combined. Breadth-first search records one
shortest path per node and includes all reached links, including cycles.

Reports are content-addressed snapshots. Identical reruns reuse the same ID.
Reports record current mappings at analysis time. They do not reconstruct
unrecorded historical relationships. A missing link or new population can
leave impacts undiscovered. Empty results cannot establish absence of impact.
Only explicit mappings and existing portfolio rows are covered. This
prototype does not parse raw policy text, migrate pinned definitions, change
assessment results, send notifications or open corrective work. Review
candidates before taking action. Use synthetic data in local SQLite.
