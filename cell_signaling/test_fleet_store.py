"""Transaction and stream isolation tests for the shared journal."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cell_signaling.fleet_store import append, connect, history, latest, latest_assessment


def event(org='example', subject='asset-A', assessed=True):
    return dict(org=org, subject=subject, kind='baseline' if assessed else 'reported',
                state=dict(at='2026-12-01T12:00:00Z', due=None, cycle=0,
                           escalated=False, status='monitoring' if assessed else 'pending'),
                outcome='supported', expires=None,
                assessment={'findings': ['test']} if assessed else None)


class FleetStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'fleet.db'
        self.db = self.open_db()

    def open_db(self):
        db = connect(self.path)
        self.addCleanup(db.close)
        return db

    def test_history_after_restart(self):
        first = event()
        with self.db:
            self.assertEqual(append(self.db, 'a', 0, first), 1)
            first['assessment']['findings'].clear()
            self.assertEqual(append(self.db, 'a', 1, event(assessed=False)), 2)
        reader = self.open_db()
        self.assertEqual(history(reader, 'a'), [event(), event(assessed=False)])
        self.assertEqual(latest(reader, 'a'), event(assessed=False))
        self.assertEqual(latest_assessment(reader, 'a'), event()['assessment'])
        self.assertEqual(dict(reader.execute(
            'SELECT revision,status FROM assets WHERE key=?', ('a',)).fetchone()),
            {'revision': 2, 'status': 'pending'})

    def test_missing(self):
        self.assertIsNone(latest(self.db, 'a'))
        self.assertIsNone(latest_assessment(self.db, 'a'))
        self.assertEqual(history(self.db, 'a'), [])

    def test_stale_writer(self):
        other = self.open_db()
        with self.db:
            append(self.db, 'a', 0, event())
            append(self.db, 'a', 1, event())
        for revision in (0, 1, 3):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, 'Stale'), other:
                append(other, 'a', revision, event())
        self.assertEqual(len(history(other, 'a')), 2)

    def test_rollback_includes_projection_and_history(self):
        with self.assertRaises(RuntimeError), self.db:
            append(self.db, 'a', 0, event())
            append(self.db, 'b', 0, event(subject='asset-B'))
            raise RuntimeError('outbox write failed')
        self.assertEqual(history(self.db, 'a'), [])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM assets').fetchone()[0], 0)

    def test_failed_snapshot_write_restores_projection(self):
        with self.db:
            append(self.db, 'a', 0, event())
            self.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON fleet_entries
                              BEGIN SELECT RAISE(ABORT,'fault'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                append(self.db, 'a', 1, event(assessed=False))
        self.assertEqual(history(self.db, 'a'), [event()])

    def test_scope_isolation(self):
        with self.db:
            append(self.db, 'a', 0, event())
            append(self.db, 'b', 0, event(org='another'))
            for key, rev, entry in (('a', 1, event(org='another')),
                                    ('b', 1, event(subject='different')),
                                    ('c', 0, event())):
                with self.assertRaises(ValueError):
                    append(self.db, key, rev, entry)
        self.assertEqual(history(self.db, 'a'), [event()])
        self.assertEqual(history(self.db, 'b'), [event(org='another')])

    def test_snapshot_immutable(self):
        with self.db:
            append(self.db, 'a', 0, event())
            for sql in ('DELETE FROM fleet_entries', 'UPDATE fleet_entries SET seq=2',
                        'INSERT OR REPLACE INTO fleet_entries SELECT * FROM fleet_entries'):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.db.execute(sql)

    def test_corrupt_projection(self):
        with self.db:
            append(self.db, 'a', 0, event())
            self.db.execute("UPDATE assets SET status='closed'")
        with self.assertRaisesRegex(ValueError, 'projection'):
            latest(self.db, 'a')
        with self.assertRaisesRegex(ValueError, 'projection'), self.db:
            append(self.db, 'a', 1, event())

    def test_corrupt_earlier_entry(self):
        with self.db:
            append(self.db, 'a', 0, event())
            append(self.db, 'a', 1, event(assessed=False))
            self.db.execute('DROP TRIGGER fleet_no_edit')
            self.db.execute("UPDATE fleet_entries SET payload=X'ff' WHERE seq=1")
        with self.assertRaisesRegex(ValueError, 'journal'):
            latest(self.db, 'a')

    def test_bad_identity_revision_or_json(self):
        for key, rev, entry in (('', 0, event()), ('a', True, event()), ('a', -1, event()),
                                ('a', 0, event('  ')), ('a', 0, dict(event(), n=float('nan'))),
                                ('a', 0, dict(event(), n=(1,)))):
            with self.assertRaises(ValueError), self.db:
                append(self.db, key, rev, entry)
        self.assertEqual(history(self.db, 'a'), [])
