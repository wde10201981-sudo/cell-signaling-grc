"""Shared local ownership journal. The caller owns the transaction.

Each stream has an indexed projection and compressed immutable entries. Hashes
detect corruption, not a privileged writer replacing the database. Reads check
one stream, never the entire population.
"""
import hashlib
import json
import sqlite3
import zlib

from .assessment_contract import require, text


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA recursive_triggers=ON')  # Guard INSERT OR REPLACE too.
        db.executescript("""
            CREATE TABLE IF NOT EXISTS assets (
                key TEXT PRIMARY KEY NOT NULL,
                org TEXT NOT NULL, subject TEXT NOT NULL,
                revision INTEGER NOT NULL, status TEXT NOT NULL, outcome TEXT NOT NULL,
                due TEXT, expires TEXT, at TEXT NOT NULL, cycle INTEGER NOT NULL,
                escalated INTEGER NOT NULL, head BLOB NOT NULL,
                UNIQUE(org,subject)
            );
            CREATE INDEX IF NOT EXISTS assets_due ON assets(status,escalated,due);
            CREATE INDEX IF NOT EXISTS assets_expiry ON assets(expires);
            CREATE INDEX IF NOT EXISTS assets_outcome ON assets(org,outcome);
            CREATE TABLE IF NOT EXISTS fleet_entries (
                key TEXT NOT NULL REFERENCES assets(key),
                seq INTEGER NOT NULL, payload BLOB NOT NULL, checksum BLOB NOT NULL,
                PRIMARY KEY(key,seq)
            ) WITHOUT ROWID;
            CREATE TRIGGER IF NOT EXISTS fleet_no_edit BEFORE UPDATE ON fleet_entries
                BEGIN SELECT RAISE(ABORT,'Immutable fleet journal'); END;
            CREATE TRIGGER IF NOT EXISTS fleet_no_delete BEFORE DELETE ON fleet_entries
                BEGIN SELECT RAISE(ABORT,'Immutable fleet journal'); END;
        """)
    except Exception:
        db.close()
        raise
    return db


def _projection(entry):
    state = entry['state']
    return (entry['org'], entry['subject'], state['status'], entry['outcome'],
            state['due'], entry['expires'], state['at'], state['cycle'], int(state['escalated']))


def _checksum(key, seq, previous, payload):
    prefix = json.dumps([key, seq], separators=(',', ':')).encode()
    return hashlib.sha256(prefix + previous + payload).digest()


def _read(db, key):
    require(text(key), 'Expected a stream key')
    rows = db.execute("""
        SELECT a.org,a.subject,a.status,a.outcome,a.due,a.expires,a.at,a.cycle,a.escalated,
               a.head,a.revision,e.seq,e.payload,e.checksum
          FROM assets a LEFT JOIN fleet_entries e ON e.key=a.key
         WHERE a.key=? ORDER BY e.seq
    """, (key,))
    entries, previous = [], b''
    for row in rows:
        seq, data = row['seq'], row['payload']
        require(seq == len(entries) + 1 and isinstance(data, bytes)
                and row['checksum'] == _checksum(key, seq, previous, data),
                'Corrupt fleet journal')
        entries.append(json.loads(zlib.decompress(data)))
        previous = row['checksum']
    if entries:
        require(row['revision'] == len(entries) and row['head'] == previous
                and row[:9] == _projection(entries[-1]), 'Corrupt fleet projection')
    return entries, previous


def history(db, key):
    return _read(db, key)[0]


def latest(db, key):
    entries = history(db, key)
    return entries[-1] if entries else None


def latest_assessment(db, key):
    return next((e['assessment'] for e in reversed(history(db, key))
                 if e['assessment'] is not None), None)


def append(db, key, expected_revision, entry):
    """Append and project one event, returning its revision without committing."""
    require(text(key) and type(expected_revision) is int and expected_revision >= 0,
            'Expected a stream key and nonnegative revision')
    require(isinstance(entry, dict) and text(entry.get('org')) and text(entry.get('subject')),
            'Expected scoped entry')
    values = _projection(entry)
    raw = json.dumps(entry, separators=(',', ':'), allow_nan=False, ensure_ascii=False).encode()
    require(json.loads(raw) == entry, 'Journal entry must round-trip as JSON')
    data = zlib.compress(raw, level=1)
    # A standalone SAVEPOINT would commit on RELEASE. Retain the caller's
    # transaction for dependency updates and outbox writes in the same unit.
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    if expected_revision:
        entries, previous = _read(db, key)
        require(len(entries) == expected_revision, 'Stale fleet revision')
        require(values[:2] == _projection(entries[-1])[:2], 'Stream scope changed')
    else:
        previous = b''
    revision = expected_revision + 1
    head = _checksum(key, revision, previous, data)
    db.execute('SAVEPOINT fleet_append')
    try:
        if expected_revision:
            updated = db.execute("""
                UPDATE assets SET status=?,outcome=?,due=?,expires=?,at=?,cycle=?,
                                  escalated=?,revision=?,head=?
                 WHERE key=? AND revision=? AND head=?
            """, (*values[2:], revision, head, key, expected_revision, previous))
            require(updated.rowcount == 1, 'Stale fleet revision')
        else:
            created = db.execute("""
                INSERT INTO assets(org,subject,status,outcome,due,expires,at,cycle,escalated,
                                   key,revision,head) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT DO NOTHING
            """, (*values, key, revision, head))
            require(created.rowcount == 1, 'Stale fleet revision or duplicate asset')
        db.execute('INSERT INTO fleet_entries VALUES(?,?,?,?)', (key, revision, data, head))
    except Exception:
        db.execute('ROLLBACK TO fleet_append')
        raise
    finally:
        db.execute('RELEASE fleet_append')
    return revision
