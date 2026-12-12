"""Current dependency index for impact discovery. The caller owns the transaction.

A relationship points from a dependent to its dependency. Traversal runs in
reverse. Each result is a reassessment candidate, never an assurance decision.
"""
from collections import deque

from .assessment_contract import digest, require, text
from .qualified_assignment import admissible, subject_key
from .responsibility_assignment import timestamp


# Typed endpoints are part of the relationship contract. An asset and its
# assessment can share a workflow key without becoming the same graph node.
_RELATIONS = {
    'owned_by': ('asset', 'party'),
    'subject_to': ('asset', 'requirement'),
    'assesses': ('assessment', 'asset'),
    'depends_on': ('asset', 'asset'),
    'member_of': ('party', 'group'),
    'implemented_by': ('requirement', 'control'),
    'supported_by': ('control', 'evidence'),
}
_TYPES = {kind for pair in _RELATIONS.values() for kind in pair}


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_edges (
        org TEXT NOT NULL, relation TEXT NOT NULL,
        dependent TEXT NOT NULL, dependency TEXT NOT NULL,
        PRIMARY KEY (org, relation, dependent, dependency)
    ) WITHOUT ROWID""")
    db.execute("""CREATE INDEX IF NOT EXISTS fleet_reverse
        ON fleet_edges(org, relation, dependency, dependent)""")
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_watermarks (
        org TEXT NOT NULL, source TEXT NOT NULL,
        revision INTEGER NOT NULL, fingerprint TEXT NOT NULL,
        PRIMARY KEY (org, source)
    ) WITHOUT ROWID""")


def claim(db, org, source, revision, payload):
    """Advance one source stream atomically. Only a replay of its head is a no-op."""
    require(text(org) and text(source), 'Expected an organization and source')
    require(type(revision) is int and 0 < revision < 2**63, 'Invalid source revision')
    fingerprint = digest(payload)
    changed = db.execute("""INSERT INTO fleet_watermarks VALUES (?, ?, ?, ?)
        ON CONFLICT(org, source) DO UPDATE SET
        revision=excluded.revision, fingerprint=excluded.fingerprint
        WHERE excluded.revision > fleet_watermarks.revision""",
        (org, source, revision, fingerprint))
    if changed.rowcount:
        return True
    head = db.execute("""SELECT revision, fingerprint FROM fleet_watermarks
        WHERE org=? AND source=?""", (org, source)).fetchone()
    require(head[0] == revision, 'Stale source revision')
    require(head[1] == fingerprint, 'Conflicting source revision')
    return False


def link(db, org, relation, dependent, dependency):
    """Register one scoped relationship using the endpoint types above."""
    require(text(relation) and relation in _RELATIONS, 'Unknown relationship')
    require(all(text(v) for v in (org, dependent, dependency)), 'Missing graph identity')
    db.execute('INSERT OR IGNORE INTO fleet_edges VALUES (?, ?, ?, ?)',
               (org, relation, dependent, dependency))


def index_packet(db, key, packet, rule):
    """Replace direct owner candidates from an already evaluated single-asset packet."""
    require(len(packet['subjects']) == 1, 'One asset per workflow key')
    org = packet['organization']
    now = timestamp(packet['evaluation_time'])
    subject = subject_key(packet['subjects'][0])
    owners = set()
    for record in packet['assignments']:
        require(record['organization'] == org, 'Cross-organization assignment')
        if (subject_key(record) == subject and record['responsibility'] == rule['responsibility']
                and record['assertion'] == 'assigned' and admissible(record, now)):
            owners.update(record['party_ids'])
    db.execute("""DELETE FROM fleet_edges WHERE org=? AND dependent=?
        AND relation IN ('owned_by', 'subject_to')""", (org, key))
    link(db, org, 'subject_to', key, rule['id'])
    link(db, org, 'assesses', key, key)
    for owner in owners:
        link(db, org, 'owned_by', key, owner)


def affected(db, org, party):
    """Only direct assignments. A dependent asset need not have the same owner."""
    return [row[0] for row in db.execute("""SELECT dependent FROM fleet_edges
        WHERE org=? AND relation='owned_by' AND dependency=? ORDER BY dependent""",
        (org, party))]


def explain(db, org, node_type, node_id, max_depth=6, limit=1000):
    """Return one shortest impact path per typed node within the requested bounds.

    Exceeding the node budget raises rather than silently claiming full coverage.
    """
    require(text(node_type) and node_type in _TYPES and text(org) and text(node_id),
            'Invalid graph node')
    require(type(max_depth) is int and 0 <= max_depth <= 64 and type(limit) is int
            and limit > 0, 'Invalid traversal bounds')
    seen = {(node_type, node_id)}
    pending = deque([(node_type, node_id, [])])
    results = []
    while pending:
        kind, identifier, path = pending.popleft()
        if len(path) == max_depth:
            continue
        for relation, (target, source) in _RELATIONS.items():
            if source != kind:
                continue
            for row in db.execute("""SELECT dependent FROM fleet_edges
                    WHERE org=? AND relation=? AND dependency=? ORDER BY dependent""",
                    (org, relation, identifier)):
                node = (target, row[0])
                if node in seen:
                    continue
                require(len(results) < limit, 'Dependency traversal exceeded node budget')
                seen.add(node)
                next_path = path + [dict(dependency_type=kind, dependency=identifier,
                                         relation=relation, dependent_type=target, dependent=row[0])]
                results.append(dict(type=target, id=row[0], path=next_path))
                pending.append((*node, next_path))
    return results
