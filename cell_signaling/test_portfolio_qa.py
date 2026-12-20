"""Integration checks for independent subject/requirement workflows."""
from pathlib import Path
import tempfile
import unittest

from cell_signaling.policy_demo import AS_OF, cases
from cell_signaling.portfolio import Portfolio


def at(day):
    return f'2027-01-{day:02d}T00:00:00Z'


class WorkflowIsolationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'cases.sqlite'
        self.portfolio = Portfolio(self.path)
        self.addCleanup(lambda: self.portfolio.close())
        examples = cases()
        self.assignment, self.owner = next(examples)
        self.eligibility, self.eligible = next(examples)
        self.key = self.assignment.workflow_key('A')
        self.other = self.eligibility.workflow_key('A')
        self.neighbor = self.assignment.workflow_key('B')

    def restart(self):
        self.portfolio.close()
        self.portfolio = Portfolio(self.path)

    def seed(self):
        missing = dict(self.owner, id='unassigned', facts=dict(self.owner['facts'], parties=[]))
        ineligible = dict(self.eligible, id='ineligible',
                          facts=dict(self.eligible['facts'], eligibility={'A': False}))
        self.portfolio.seed([(self.assignment, 'A', [missing]),
                             (self.eligibility, 'A', [ineligible]),
                             (self.assignment, 'B', [])], AS_OF)

    def status(self, key):
        return self.portfolio.history(key)[-1]['state']['status']

    def proof(self):
        return dict(self.owner, id='reconciled', valid_from=at(3), received_at=at(3))

    def test_independent_work_and_restart(self):
        self.seed()
        for key in (self.key, self.other, self.neighbor):
            self.assertEqual(self.status(key), 'open')
        siblings = [self.portfolio.history(key) for key in (self.other, self.neighbor)]
        self.portfolio.report(self.key, at(2), 'Operations', 'Owner recorded')
        self.portfolio.observe(self.assignment, 'A', [self.proof()], at(3), 'Assurance')
        self.restart()
        self.assertEqual(self.status(self.key), 'verified')
        with self.assertRaises(ValueError):
            self.portfolio.approve(self.other, at(4), 'Governance', 'Different obligation')
        self.portfolio.approve(self.key, at(4), 'Governance', 'Checked owner')
        self.assertEqual(self.status(self.key), 'closed')
        self.assertEqual(siblings, [self.portfolio.history(key)
                                    for key in (self.other, self.neighbor)])

    def test_unauthorized_shortcuts_leave_history_unchanged(self):
        self.seed()
        before = self.portfolio.history(self.key)
        with self.assertRaises(ValueError):
            self.portfolio.report(self.key, at(2), 'Assurance', 'Wrong role')
        self.assertEqual(self.portfolio.history(self.key), before)
        self.portfolio.report(self.key, at(2), 'Operations', 'Reconciled')
        pending = self.portfolio.history(self.key)
        with self.assertRaises(ValueError):
            self.portfolio.observe(self.assignment, 'A', [self.proof()], at(3), 'Operations')
        with self.assertRaises(ValueError):
            self.portfolio.approve(self.key, at(4), 'Governance', 'Missing proof')
        self.assertEqual(self.portfolio.history(self.key), pending)

    def test_cross_subject_proof_cannot_verify(self):
        self.seed()
        self.portfolio.report(self.key, at(2), 'Operations', 'Reconciled')
        wrong = dict(self.proof(), workflow=self.neighbor)
        try:
            self.portfolio.observe(self.assignment, 'A', [wrong], at(3), 'Assurance')
        except ValueError:
            pass  # Either intake rejection or recorded insufficient evidence is safe.
        self.assertIn(self.status(self.key), ('pending', 'open'))
        self.assertEqual(self.status(self.neighbor), 'open')

    def test_expiry_before_approval(self):
        self.seed()
        self.portfolio.report(self.key, at(2), 'Operations', 'Reconciled')
        short = dict(self.proof(), valid_until=at(4))
        self.portfolio.observe(self.assignment, 'A', [short], at(3), 'Assurance')
        with self.assertRaises(ValueError):
            self.portfolio.approve(self.key, at(4), 'Governance', 'Expired')
        self.assertEqual(self.status(self.key), 'verified')

    def test_interrupted_seed_is_retryable(self):
        def interrupted():
            yield self.assignment, 'A', [self.owner]
            raise RuntimeError('Interrupted inventory')

        with self.assertRaisesRegex(RuntimeError, 'Interrupted inventory'):
            self.portfolio.seed(interrupted(), AS_OF)
        self.restart()
        self.seed()
        self.assertEqual(self.status(self.key), 'open')

    def test_recovery_requires_new_evidence_in_each_cycle(self):
        self.seed()
        self.portfolio.report(self.key, at(2), 'Operations', 'Updated')
        self.portfolio.observe(self.assignment, 'A', [self.proof()], at(3), 'Assurance')
        self.portfolio.approve(self.key, at(4), 'Governance', 'Reviewed')
        self.portfolio.observe(self.assignment, 'A', [], at(5), 'Assurance')
        self.portfolio.report(self.key, at(6), 'Operations', 'Updated again')
        replay = dict(self.proof(), valid_from=at(7), received_at=at(7))
        with self.assertRaises(ValueError):
            self.portfolio.observe(self.assignment, 'A', [replay], at(7), 'Assurance')
        self.assertEqual(self.status(self.key), 'pending')

    def test_verification_invalidated_before_approval(self):
        self.seed()
        self.portfolio.report(self.key, at(2), 'Operations', 'Updated')
        self.portfolio.observe(self.assignment, 'A', [self.proof()], at(3), 'Assurance')
        self.portfolio.observe(self.assignment, 'A', [], at(4), 'Assurance')
        self.assertEqual(self.status(self.key), 'open')
        with self.assertRaises(ValueError):
            self.portfolio.approve(self.key, at(5), 'Governance', 'Prior proof')

    def test_escalation_does_not_propagate_to_siblings(self):
        self.seed()
        self.portfolio.escalate(self.key, at(9), 'Assurance')
        self.assertTrue(self.portfolio.history(self.key)[-1]['state']['escalated'])
        for key in (self.other, self.neighbor):
            self.assertFalse(self.portfolio.history(key)[-1]['state']['escalated'])
        with self.assertRaises(ValueError):
            self.portfolio.escalate(self.key, at(10), 'Assurance')
