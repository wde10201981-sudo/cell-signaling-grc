# Phase 2 · Multi-asset ownership recovery

The exercise models one organization, one information asset namespace, one
qualified-ownership requirement and six logical cells in one local process.
Use synthetic data only. Phase 1 modules and journals remain separate and
usable with their original commands. There is no automatic database conversion.

## Run and inspect

Use Python 3.11+ with SQLite JSON functions. From the repository root run

```powershell
python -m cell_signaling.fleet_demo --assets 10000 --database local-output/fleet.sqlite
python -m cell_signaling.fleet_dashboard local-output/fleet.sqlite local-output/fleet.html
Start-Process local-output/fleet.html
python -m cell_signaling.fleet_monitor local-output/fleet.sqlite --at 2026-12-15T12:00:00Z
python -m unittest discover -s cell_signaling
```

The demo and exporter refuse to replace existing files. Omit the database
option for a temporary demo. The report is a static snapshot. Export a new
file to see later changes. Filtering works offline. The dashboard summarizes
all recorded routes and cycles and displays up to 500 recent signals and
the full asset projection. Mean times include cycles with both timestamps.
The figures are simulated elapsed time, not measured service performance.

To stop at the incident and examine a case before any corrective work, run
this Python example from the repository root using a fresh database.

```python
from contextlib import closing
from cell_signaling.fleet import Fleet
from cell_signaling.fleet_dashboard import write
from cell_signaling.fleet_graph import explain
from cell_signaling.loop_example import at

with closing(Fleet('incident.sqlite')) as f:
    f.seed(1000)
    paths = explain(f.db, 'DEMO', 'party', 'EMP-00124')
    print(len(paths), 'dependent assets and assessments')
    print(f.terminate('EMP-00124', 1, at(2)))
    print(f.tick(at(3)))
    print(f.history('ASSET-000012')[-1]['outcome'])
write('incident.sqlite', 'incident.html')
```

## What the demonstration establishes

The initial population has supported ownership. On simulated December 2,
2026, Identity Operations records the departure of EMP-00124. Asset Management
discovers direct ownership candidates. Security Assurance evaluates each
snapshot with the Phase 1 qualified assignment rules.

| Result for populations of at least 47 | Assets | Response |
| --- | ---: | --- |
| Supported | 12 | Another eligible owner remains |
| Gap | 25 | Open work and notify Technology Risk |
| Not established | 7 | Investigate incomplete owner lists |
| Needs review | 3 | Reconcile conflicting attestations |

The demo escalates the 35 unresolved cases after seven days. It then scripts
three separate roles. Business Ownership reports completion, Assurance checks
new assignment and eligibility proof, and Governance approves closure. A
subsequent assessment resumes monitoring. The example generates replacement
records locally. It never modifies an actual identity or asset register.

## Contracts and operations

- `fleet.py` coordinates SQLite transactions. `seed(n)` requires an empty fleet.
  Each organization and subject pair is unique. The database pins the rule,
  roles and organization. Typed scope is checked against the first assessment.
- `fleet_graph.py` indexes reviewed assignments and requirement links. Its
  bounded reverse traversal returns impact candidates with paths and detects
  cycles. Only direct ownership candidates drive termination assessments.
- `terminate(party, revision, at)` atomically records a departure, reassessments,
  work and message intents. Exact replay of the current source head is a no-op.
  Stale or conflicting revisions fail. One rejected asset rolls back the batch.
  The synthetic feed supports departures only. Rehire is outside this exercise.
- `observe(packet, 'Assurance')` takes a complete replacement snapshot for one
  asset. Submit withdrawals by setting the relevant record's withdrawn flag
  and advancing evaluation time. Retain conflicts. Completeness and source
  accuracy are caller assertions. The fixture reconciles each asset separately.
- `report`, `observe` and `approve` require the expected role and increasing,
  offset-aware timestamps. Reports and approvals require notes. Verification
  requires new evidence IDs, receipt and validity starting after the preceding
  work event. Closure recomputes the assessment at approval time. Expired
  proof may be refreshed. The latest packet must include all known changes.
- `revise_definition(criterion, revision, at, 'Governance', note)` requires
  a new criterion version and matching canonical fingerprint. It stores the
  change and reassesses all assets in one transaction. Old eligibility evidence
  cannot support a changed definition. Supply reviewed replacement evidence
  bound to the new criterion. The bundled repair fixture targets the initial rule.
- `fleet_store.py` checks a compressed per-asset hash chain and the current
  projection. A privileged database writer could replace both. Reads validate
  a whole asset stream. SQLite serializes writers. Retain protected backups.
- `fleet_signals.py` defines the fixed cell registry, permitted sender and
  recipient, schema, causal chain and durable inbox. Local assessment runs
  synchronously. Message receipts gate reporting, verification and approval.
  Human actions can initiate first delivery. Failed delivery requires a monitor
  retry. A cell listed in `tick(at, unavailable=('CELL-004',))` is unavailable
  for that pass only. Three failed attempts quarantine a message. Inspect
  `fleet_signals.trace(f.db, signal_id)`, correct availability, then call
  `fleet_signals.replay(f.db, signal_id)` inside `with f.db:` and run another tick.
- `fleet_monitor` without `--at` or `--once` uses the wall clock every 60 seconds
  until interrupted. Restart against the same database to resume. Use simulated
  timestamps for the dated fixture. A pass processes up to 1,000 evidence
  boundaries, 1,000 overdue work items and 1,000 delivery attempts. Repeat
  passes for larger backlogs. A clock tick cannot approve or certify recovery.
  On failure the pass rolls back. Investigate and restart after correction.

## Limits

The role names and source records are trusted inputs. No network transport,
authentication, unattended organizational decisions, risk scoring, external
connectors or AI inference are included. The six cells share an application
and database. Risk receives notices. There is no risk acceptance workflow.
A supported synthetic population does not establish enterprise compliance.

## Local acceptance measurements

One run per size on the development host with file-backed SQLite. Seeding
includes generating and assessing each baseline. Impact time measures only
the indexed departure transaction for 47 candidates. Delivery, escalation,
remediation and approval occur afterwards.

| Assets | Seed seconds | Impact seconds | Recovered | Local deliveries |
| ---: | ---: | ---: | ---: | ---: |
| 10,000 | 5.4022 | 0.0438 | 35 | 248 |
| 100,000 | 55.4999 | 0.0480 | 35 | 248 |

Both runs ended with all assets monitoring and no queued or quarantined
messages. This workload scales the inventory while holding affected assets
constant. It does not measure a simultaneous 100,000-case incident, many
concurrent writers or a production service level.
