"""Local workflow journal invariants."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cell_signaling.loop_store import Journal


class JournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'workflow.sqlite'
        self.log = Journal(self.path)
        self.addCleanup(self.log.close)

    def test_snapshots_survive_restart_in_stream_order(self):
        entry = {'work': ['opened']}
        self.log.append('a', 0, entry)
        self.log.append('b', 0, {})
        entry['work'].append('submitted')
        self.log.append('a', 1, entry)
        self.log.close()
        reader = Journal(self.path)
        self.addCleanup(reader.close)
        self.assertEqual(reader.history('a'), [{'work': ['opened']}, entry])
        self.assertEqual(reader.history('b'), [{}])
        self.assertEqual(reader.history('missing'), [])

    def test_stale_writer_cannot_overwrite_or_fork(self):
        other = Journal(self.path)
        self.addCleanup(other.close)
        count = len(other.history('a'))
        self.log.append('a', 0, {'first': True})
        with self.assertRaisesRegex(ValueError, 'Stale'):
            other.append('a', count, {'lost': True})
        other.append('a', 1, {'second': True})
        self.assertEqual(self.log.history('a'), [{'first': True}, {'second': True}])

    def test_reject_non_json_without_advancing(self):
        for bad in ([], {'n': float('nan')}, {1: 'key'}):
            with self.assertRaises(ValueError):
                self.log.append('a', 0, bad)
        self.assertEqual(self.log.history('a'), [])

    def assert_corruption_detected(self, sql):
        self.log.append('a', 0, {'review': True})
        self.log.append('a', 1, {})
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        with db:
            db.execute(sql)
        with self.assertRaisesRegex(ValueError, 'Invalid journal'):
            self.log.history('a')
        with self.assertRaisesRegex(ValueError, 'Invalid journal'):
            self.log.append('a', 2, {})

    def test_edited_snapshot(self):
        self.assert_corruption_detected("UPDATE loop_entries SET payload = '{}' WHERE revision = 1")

    def test_truncated_history(self):
        self.assert_corruption_detected('DELETE FROM loop_entries WHERE revision = 2')
