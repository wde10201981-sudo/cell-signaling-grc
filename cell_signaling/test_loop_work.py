"""Transition, separation of duties, and deadline checks."""
import unittest

from cell_signaling.loop_work import advance
from cell_signaling.responsibility_assignment import timestamp


ROLES = dict(owner='Sam', reviewer='Ali', approver='Jo')


def step(state, kind, day, actor='Ali', note=''):
    return advance(state, kind, f'2026-12-{day:02d}T12:00:00Z', actor, ROLES, note)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.baseline = step({}, 'baseline', 1)
        self.open = step(self.baseline, 'deviation', 2)
        self.pending = step(self.open, 'reported', 3, 'Sam', 'Reassigned')
        self.verified = step(self.pending, 'verified', 4)

    def test_cycle_and_recurrence(self):
        self.assertEqual(self.open['status'], 'open')
        self.assertEqual(self.pending['status'], 'pending')
        self.assertEqual(self.verified['completed_at'], self.pending['at'])
        closed = step(self.verified, 'closed', 5, 'Jo', 'Reviewed proof')
        self.assertEqual(step(closed, 'deviation', 6)['cycle'], 2)
        resumed = step(closed, 'monitored', 6)
        self.assertEqual(resumed['status'], 'monitoring')
        self.assertEqual(step(resumed, 'deviation', 7)['cycle'], 2)

    def test_overdue_once_per_deadline(self):
        with self.assertRaises(ValueError):
            step(self.open, 'escalated', 9)
        flagged = step(self.open, 'escalated', 10)
        self.assertTrue(flagged['escalated'])
        with self.assertRaises(ValueError):
            step(flagged, 'escalated', 11)
        reported = step(flagged, 'reported', 11, 'Sam', 'Updated')
        for previous in (reported, self.verified):
            renewed = step(previous, 'failed', 12)
            self.assertEqual(renewed['cycle'], 1)
            self.assertIsNone(renewed['completed_at'])
            self.assertFalse(renewed['escalated'])
            self.assertEqual(timestamp(renewed['due']).day, 19)
            self.assertTrue(step(renewed, 'escalated', 20)['escalated'])

    def test_wrong_role_stage_or_missing_reason(self):
        for state, kind, actor, note in (
            (self.open, 'reported', 'Ali', 'Done'),
            (self.open, 'reported', 'Sam', ' '),
            (self.pending, 'closed', 'Jo', 'Skip verification'),
            (self.open, 'verified', 'Ali', ''),
            (self.verified, 'closed', 'Sam', 'Self-approval'),
            (self.verified, 'closed', 'Jo', ''),
            (self.open, 'baseline', 'Ali', ''),
            (self.pending, 'verified', 'Sam', ''),
        ):
            with self.subTest(kind=kind, actor=actor), self.assertRaises(ValueError):
                step(state, kind, 6, actor, note)

    def test_distinct_actors_and_monotonic_aware_times(self):
        for name in ('Sam', 'sam', ' ', ' Sam '):
            with self.assertRaises(ValueError):
                advance({}, 'baseline', self.baseline['at'], 'Ali', dict(ROLES, approver=name))
        for at in (self.open['at'], '2026-12-02T13:00:00+02:00', '2026-12-03T12:00:00'):
            with self.assertRaises(ValueError):
                advance(self.open, 'reported', at, 'Sam', ROLES, 'Reassigned')
