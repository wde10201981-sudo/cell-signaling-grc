from contextlib import closing
import unittest

from cell_signaling.policy_demo import AS_OF, cases
from cell_signaling.portfolio import Portfolio


class PortfolioTests(unittest.TestCase):
    def test_all_patterns_on_one_asset(self):
        with closing(Portfolio(':memory:')) as db:
            db.seed(((r, 'A', [e]) for r, e in cases()), AS_OF)
            assets = db.asset('DEMO', 'demo', 'case', 'A')
            self.assertEqual(len(assets), 15)
            self.assertEqual(db.summary()['outcome'], {'supported': 15})
            self.assertFalse(db.asset('other', 'demo', 'case', 'A'))
            for asset in assets:
                result = db.history(asset['key'])[0]['assessment']
                self.assertEqual(result['fingerprint'], asset['fingerprint'])

    def test_reminder_and_wrong_requirement(self):
        with closing(Portfolio(':memory:')) as db:
            (a, first), (b, second) = list(cases())[:2]
            db.seed([(a, 'A', [first]), (b, 'A', [second])], AS_OF)
            when = '2027-01-02T00:00:00Z'
            key = a.workflow_key('A')
            db.schedule(key, when, 'Assurance')
            self.assertFalse(db.due(AS_OF))
            with self.assertRaises(ValueError):
                db.observe(a, 'A', [second], when, 'Assurance')
            db.observe(b, 'A', [second], when, 'Assurance')
            self.assertEqual(db.due(when), [key])
            db.observe(a, 'A', [first], when, 'Assurance')
            self.assertFalse(db.due(when))

    def test_duplicate_batch_rolls_back(self):
        with closing(Portfolio(':memory:')) as db:
            a, first = next(cases())
            with self.assertRaises(ValueError):
                db.seed([(a, 'A', [first])] * 2, AS_OF)
            self.assertFalse(db.summary()['status'])
