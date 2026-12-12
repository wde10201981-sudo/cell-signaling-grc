"""Local append-only workflow snapshots.

Chain and head checks detect accidental edits and missing entries, including
a truncated tail. They cannot defeat a writer who can replace the database.
"""
import json
import sqlite3

from .assessment_contract import digest, text


class Journal:
    def __init__(self, path):
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS loop_entries (
                stream TEXT NOT NULL, revision INTEGER NOT NULL,
                payload TEXT NOT NULL, checksum TEXT NOT NULL,
                PRIMARY KEY (stream, revision)
            );
            CREATE TABLE IF NOT EXISTS loop_heads (
                stream TEXT PRIMARY KEY, checksum TEXT NOT NULL
            );
        """)

    def close(self):
        self._db.close()

    def _read(self, key):
        if not text(key):
            raise ValueError('Journal key must be nonempty text')
        entries, previous = [], None
        rows = self._db.execute(
            'SELECT revision, payload, checksum FROM loop_entries '
            'WHERE stream = ? ORDER BY revision', (key,))
        for revision, payload, checksum in rows:
            if revision != len(entries) + 1 or checksum != digest([key, revision, previous, payload]):
                raise ValueError('Invalid journal chain')
            entries.append(json.loads(payload))
            previous = checksum
        head = self._db.execute('SELECT checksum FROM loop_heads WHERE stream = ?', (key,)).fetchone()
        if head != ((previous,) if entries else None):
            raise ValueError('Invalid journal head')
        return entries, previous

    def history(self, key):
        with self._db:
            self._db.execute('BEGIN')
            return self._read(key)[0]

    def append(self, key, expected_count, entry):
        """Commit only if no other writer advanced this stream since the read."""
        if type(expected_count) is not int or expected_count < 0 or not isinstance(entry, dict):
            raise ValueError('Expected a nonnegative count and a JSON object')
        payload = json.dumps(entry, sort_keys=True, separators=(',', ':'), allow_nan=False)
        if json.loads(payload) != entry:
            raise ValueError('Journal entry must round-trip as JSON')
        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            entries, previous = self._read(key)
            if len(entries) != expected_count:
                raise ValueError('Stale journal revision')
            revision = expected_count + 1
            checksum = digest([key, revision, previous, payload])
            self._db.execute('INSERT INTO loop_entries VALUES (?, ?, ?, ?)',
                             (key, revision, payload, checksum))
            self._db.execute('INSERT INTO loop_heads VALUES (?, ?) '
                             'ON CONFLICT(stream) DO UPDATE SET checksum=excluded.checksum',
                             (key, checksum))
