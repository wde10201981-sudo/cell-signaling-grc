"""Persistent, local-only message exchange tests."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from cell_signaling import fleet_signals as bus
from cell_signaling.loop_example import at


def connect(path=':memory:'):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    bus.init(db)
    return db


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)

    def send(self, **overrides):
        data = dict(kind='termination', org='DEMO', subject='EMP-1', revision=1,
                    at=at(1), payload={'evidence': ['HR-1']})
        data.update(overrides)
        return bus.emit(self.db, **data)

    def test_authority_and_versioned_routes(self):
        self.assertEqual(len(bus.CELLS), 6)
        for kind, (source, target) in bus.ROUTES.items():
            with self.subTest(kind=kind):
                event = self.send(kind=kind, source=source, destination=target)
                envelope, = bus.trace(self.db, event)
                self.assertEqual(envelope['schema_version'], '1.0')
                self.assertEqual(envelope['source'], source)
                self.assertEqual(envelope['destination'], target)
                with self.assertRaises(ValueError):
                    self.send(kind=kind, source=target)
                with self.assertRaises(ValueError):
                    self.send(kind=kind, destination=source)

    def test_invalid_envelopes_are_rejected_before_queuing(self):
        for key, value in (('kind', 'bogus'), ('org', ''), ('subject', ' '), ('at', '2026-01-01'),
                           ('revision', True), ('revision', 0), ('payload', []), ('signal_id', ''),
                           ('payload', {'x': float('nan')}), ('parent', 'missing')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.send(**{key: value})
        self.assertEqual(sum(bus.stats(self.db).values()), 0)

    def test_dedup_and_conflicting_reuse(self):
        root = self.send(signal_id='E-1')
        self.assertEqual(self.send(), root)
        self.assertEqual(self.send(signal_id=root), root)
        for kwargs in ({'signal_id': root, 'subject': 'EMP-2'}, {'payload': {'x': 1}},
                       {'signal_id': 'E-2'}, {'signal_id': root, 'revision': 2}):
            with self.assertRaises(ValueError):
                self.send(**kwargs)
        self.assertEqual(bus.drain(self.db, at(1)), 1)
        self.assertEqual(self.send(), root)
        self.assertEqual(bus.drain(self.db, at(1)), 0)
        with self.assertRaises(ValueError):
            bus.replay(self.db, root)

    def test_causal_fanout_and_tracing(self):
        root = self.send()
        for index in range(47):
            child = self.send(kind='reassess', parent=root, subject=str(index))
            work = self.send(kind='assigned', parent=child, subject=str(index))
        self.assertEqual(bus.drain(self.db, at(2), limit=10), 10)
        self.assertEqual(bus.drain(self.db, at(2)), 85)
        chain = bus.trace(self.db, work)
        self.assertEqual([e['signal_id'] for e in chain], [root, child, work])
        self.assertTrue(all(e['correlation'] == root for e in chain))
        self.assertEqual(chain[0]['payload'], {'evidence': ['HR-1']})
        self.assertEqual(bus.stats(self.db)['delivered'], 95)

    def test_scope_and_time_bounds(self):
        root = self.send(at=at(2))
        for bogus in (dict(org='OTHER', at=at(2)), dict(at=at(1))):
            with self.assertRaises(ValueError):
                self.send(kind='reassess', parent=root, **bogus)
        self.assertEqual(bus.drain(self.db, at(1)), 0)
        self.assertEqual(bus.drain(self.db, at(2)), 1)

    def test_rollback_includes_delivery(self):
        self.db.execute('BEGIN')
        self.send()
        bus.init(self.db)
        self.assertEqual(bus.drain(self.db, at(1)), 1)
        self.db.rollback()
        for table in ('fleet_outbox', 'fleet_inbox', 'fleet_delivery_history'):
            self.assertEqual(self.db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0], 0)

    def test_quarantine_restart_and_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.db'
            self.db.close()
            self.db = connect(path)
            try:
                root = self.send()
                self.send(kind='reassess', parent=root)
                for _ in range(3):
                    self.assertEqual(bus.drain(self.db, at(2), ['CELL-003']), 0)
                self.db.commit()
            finally:
                self.db.close()
            self.db = connect(path)
            try:
                self.assertEqual(bus.stats(self.db), dict(quarantined=1, queued=1, delivered=0, stale=0))
                self.assertEqual(bus.drain(self.db, at(3)), 0)
                bus.replay(self.db, root)
                self.assertEqual(bus.drain(self.db, at(3)), 2)
                self.assertEqual(self.db.execute('SELECT COUNT(*) FROM fleet_delivery_history').fetchone()[0], 5)
            finally:
                self.db.close()

    def test_stale_suppression_respects_scope(self):
        self.send(revision=2)
        self.assertEqual(bus.drain(self.db, at(2)), 1)
        old = self.send()
        self.send(kind='reassess', parent=old)
        self.send(org='OTHER')
        self.send(subject='EMP-2')
        self.assertEqual(bus.drain(self.db, at(3)), 2)
        self.assertEqual(bus.stats(self.db)['stale'], 2)

    def test_unrecognized_version_quarantined(self):
        self.send()
        self.db.execute("UPDATE fleet_outbox SET schema_version='unknown'")
        self.assertEqual(bus.drain(self.db, at(1)), 0)
        self.assertEqual(bus.stats(self.db)['quarantined'], 1)

    def test_unknown_offline_cells_and_limits(self):
        for options in (dict(limit=0), dict(limit=True), dict(unavailable=['CELL-999'])):
            with self.assertRaises(ValueError):
                bus.drain(self.db, at(1), **options)

    def test_paged_delivery_skips_blocked_descendants(self):
        root = self.send()
        for i in range(520):
            self.send(kind='reassess', parent=root, subject=str(i))
        independent = self.send(kind='verified', subject='Other')
        self.assertEqual(bus.drain(self.db, at(1), unavailable=['CELL-003']), 1)
        self.assertEqual(bus.trace(self.db, independent)[0]['status'], 'delivered')
        self.assertEqual(bus.drain(self.db, at(2)), 521)
        self.assertEqual(bus.stats(self.db)['delivered'], 522)

    def test_offline_recipient_and_equivalent_timestamp(self):
        event = self.send()
        self.assertEqual(event, self.send(at='2026-12-01T07:00:00-05:00'))
        self.assertEqual(bus.drain(self.db, at(1), unavailable=['CELL-002']), 0)
        self.assertEqual(bus.drain(self.db, at(2)), 1)
        self.assertEqual(bus.trace(self.db, event)[0]['attempts'], 2)
