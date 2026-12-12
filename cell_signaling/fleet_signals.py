"""Durable local routing for the six-cell ownership exercise.

The caller owns the SQLite transaction and serializes writers. Inbox delivery is
a receipt, never an approval. Routes constrain declared roles, not authentication.
"""
import json
from datetime import timezone
from types import MappingProxyType
from uuid import uuid4

from .assessment_contract import require, text
from .responsibility_assignment import timestamp

CELLS = MappingProxyType({
    'CELL-001': 'Enterprise Governance',
    'CELL-002': 'Asset Management',
    'CELL-003': 'Identity Operations',
    'CELL-004': 'Business Ownership',
    'CELL-005': 'Security Assurance',
    'CELL-006': 'Technology Risk',
})
ROUTES = MappingProxyType({
    'termination': ('CELL-003', 'CELL-002'),
    'reassess': ('CELL-002', 'CELL-005'),
    'assigned': ('CELL-005', 'CELL-004'),
    'risk': ('CELL-005', 'CELL-006'),
    'report': ('CELL-004', 'CELL-005'),
    'verified': ('CELL-005', 'CELL-001'),
    'closed': ('CELL-001', 'CELL-004'),
    'escalate': ('CELL-005', 'CELL-006'),
    'changed': ('CELL-001', 'CELL-005'),
})
MAX_ATTEMPTS = 3


def init(db):
    # executescript would implicitly commit an enclosing transaction.
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_outbox (
        signal_id TEXT PRIMARY KEY, schema_version TEXT NOT NULL DEFAULT '1.0',
        kind TEXT NOT NULL, source TEXT NOT NULL, destination TEXT NOT NULL,
        org TEXT NOT NULL, subject TEXT NOT NULL, revision INTEGER NOT NULL,
        at TEXT NOT NULL, utc TEXT NOT NULL, payload TEXT NOT NULL, parent TEXT,
        correlation TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
        attempts INTEGER NOT NULL DEFAULT 0,
        UNIQUE(org,subject,kind,revision))""")
    db.execute('CREATE INDEX IF NOT EXISTS fleet_pending ON fleet_outbox(status,utc)')
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_inbox (
        signal_id TEXT PRIMARY KEY, delivered_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_delivery_history (
        signal_id TEXT NOT NULL, attempted_at TEXT NOT NULL, result TEXT NOT NULL)""")


def _utc(at):
    return timestamp(at).astimezone(timezone.utc).isoformat(timespec='microseconds')


def _get(db, signal_id):
    require(text(signal_id), 'Expected signal ID')
    row = db.execute('SELECT * FROM fleet_outbox WHERE signal_id=?', (signal_id,)).fetchone()
    require(row is not None, 'Signal not found')
    return row


def emit(db, kind, org, subject, revision, at, payload, parent=None, signal_id=None,
         *, source=None, destination=None):
    """Enqueue once per organization, subject, kind and source revision."""
    require(text(kind) and kind in ROUTES, 'Unknown signal kind')
    sender, recipient = ROUTES[kind]
    require(source is None or source == sender, 'Unauthorized source')
    require(destination is None or destination == recipient, 'Unauthorized destination')
    require(text(org) and text(subject), 'Missing signal scope')
    require(type(revision) is int and 0 < revision < 2**63, 'Invalid source revision')
    require(signal_id is None or text(signal_id), 'Invalid signal ID')
    require(isinstance(payload, dict), 'Expected payload object')
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)
    require(json.loads(encoded) == payload, 'Expected JSON payload')
    utc = _utc(at)
    existing = db.execute("""SELECT * FROM fleet_outbox WHERE signal_id=? OR
        (org=? AND subject=? AND kind=? AND revision=?)""",
        (signal_id, org, subject, kind, revision)).fetchall()
    if existing:
        old = existing[0]
        require(len(existing) == 1 and (signal_id is None or signal_id == old['signal_id'])
                and (org, subject, kind, revision, utc, encoded, parent) ==
                tuple(old[k] for k in ('org', 'subject', 'kind', 'revision', 'utc', 'payload', 'parent')),
                'Conflicting signal ID or revision')
        return old['signal_id']

    signal_id = signal_id or str(uuid4())
    correlation = signal_id
    if parent is not None:
        prior = _get(db, parent)
        require(prior['org'] == org and prior['utc'] <= utc, 'Invalid causal scope or time')
        correlation = prior['correlation']
    db.execute("""INSERT INTO fleet_outbox
        (signal_id,kind,source,destination,org,subject,revision,at,utc,payload,parent,correlation)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (signal_id, kind, sender, recipient, org, subject, revision, at, utc, encoded,
         parent, correlation))
    return signal_id


def _due(db, now, batch):
    # Materialize a bounded page before changing the status index it scans.
    after = ('', 0)
    while True:
        rows = db.execute("""SELECT rowid,* FROM fleet_outbox
            WHERE status='queued' AND utc<=? AND (utc,rowid)>(?,?)
            ORDER BY utc,rowid LIMIT ?""", (now, *after, batch)).fetchall()
        if not rows:
            return
        yield from rows
        after = (rows[-1]['utc'], rows[-1]['rowid'])


def drain(db, at, unavailable=(), limit=1000, *, first_only=False):
    """Try each eligible delivery once per call, ordered by time then insertion.

    Children wait for their parent. A superseded parent suppresses its descendants.
    Quarantined parents block their own children until an explicit replay.
    """
    require(type(limit) is int and limit > 0, 'Positive delivery limit required')
    offline = set(unavailable)
    require(offline <= CELLS.keys(), 'Unknown offline cell')
    now = _utc(at)
    delivered = 0
    attempted = 0
    for row in _due(db, now, min(limit, 512)):
        if first_only and row['attempts']:
            continue
        event = row['signal_id']
        parent_state = _get(db, row['parent'])['status'] if row['parent'] else 'delivered'
        if parent_state in ('queued', 'quarantined'):
            continue
        newer = db.execute("""SELECT 1 FROM fleet_outbox WHERE org=? AND subject=?
            AND kind=? AND revision>? AND status='delivered' LIMIT 1""",
            (row['org'], row['subject'], row['kind'], row['revision'])).fetchone()
        if parent_state == 'stale' or newer:
            state = 'stale'
        elif (row['schema_version'] != '1.0' or
              ROUTES.get(row['kind']) != (row['source'], row['destination'])):
            state = 'quarantined'
        elif offline.intersection((row['source'], row['destination'])):
            state = 'quarantined' if row['attempts'] + 1 >= MAX_ATTEMPTS else 'queued'
        else:
            db.execute('INSERT INTO fleet_inbox VALUES (?,?)', (event, at))
            delivered += 1
            state = 'delivered'
        db.execute('UPDATE fleet_outbox SET status=?,attempts=attempts+1 WHERE signal_id=?',
                   (state, event))
        db.execute('INSERT INTO fleet_delivery_history VALUES (?,?,?)', (event, at, state))
        attempted += 1
        if attempted == limit:
            break
    return delivered


def replay(db, signal_id):
    """Requeue a quarantined event without deleting earlier delivery attempts."""
    require(_get(db, signal_id)['status'] == 'quarantined', 'Only quarantined events may replay')
    db.execute("UPDATE fleet_outbox SET status='queued',attempts=0 WHERE signal_id=?", (signal_id,))


def trace(db, signal_id):
    """Return the causal lineage of one signal, oldest first."""
    chain, seen = [], set()
    while True:
        row = dict(_get(db, signal_id))
        require(signal_id not in seen, 'Cyclic signal history')
        seen.add(signal_id)
        row['payload'] = json.loads(row['payload'])
        chain.append(row)
        if row['parent'] is None:
            return chain[::-1]
        signal_id = row['parent']


def stats(db):
    result = dict(queued=0, delivered=0, quarantined=0, stale=0)
    result.update(db.execute('SELECT status,count(*) FROM fleet_outbox GROUP BY status'))
    return result
