import tempfile
import unittest
from pathlib import Path

from cell_signaling.homeostasis import OwnershipLoop
from cell_signaling.homeostasis_demo import ROLES, run
from cell_signaling.loop_example import at, packet, rule


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'case.sqlite'

    def connect(self):
        loop = OwnershipLoop(self.path, rule(), ROLES)
        self.addCleanup(loop.close)
        return loop

    def test_recovery_restart_and_recurrence(self):
        history = run(self.path)
        self.assertEqual([e['kind'] for e in history], [
            'baseline', 'deviation', 'escalated', 'reported', 'failed',
            'reported', 'verified', 'closed', 'monitored'])
        for index in (1, 4):
            trigger, work = history[index]['signals']
            self.assertEqual(work['parent_signal_id'], trigger['signal_id'])
            self.assertEqual(work['destination'], 'operations')
            self.assertEqual(work['payload']['owner'], ROLES['owner'])
        loop = self.connect()
        self.assertEqual(loop.history(), history)
        event = loop.observe(packet(17, 'needs_review'), 'Assurance')
        self.assertEqual(event['state']['cycle'], 2)
        self.assertEqual(event['signals'][0]['payload']['outcome'], 'needs_review')
        self.assertEqual(loop.history()[:-1], history)

    def test_pinned_configuration_and_stale_session(self):
        loop = self.connect()
        loop.observe(packet(1), 'Assurance')
        other = self.connect()
        loop.observe(packet(2, 'gap'), 'Assurance')
        with self.assertRaises(ValueError):
            other.report(at(3), 'Operations', 'Unseen case')
        with self.assertRaises(ValueError):
            OwnershipLoop(self.path, rule(), dict(ROLES, owner='Other'))
        with self.assertRaises(ValueError):
            OwnershipLoop(self.path, dict(rule(), version='new'), ROLES)

    def test_no_unproven_baseline_or_automatic_recovery(self):
        loop = self.connect()
        with self.assertRaises(ValueError):
            loop.observe(packet(1, 'not_established'), 'Assurance')
        loop.observe(packet(2), 'Assurance')
        loop.observe(packet(3, 'not_established'), 'Assurance')
        with self.assertRaises(ValueError):
            loop.observe(packet(4), 'Assurance')
        self.assertEqual(len(loop.history()), 2)
