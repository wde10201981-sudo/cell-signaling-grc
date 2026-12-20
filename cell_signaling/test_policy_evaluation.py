import unittest

from cell_signaling.policy_demo import AS_OF, cases
from cell_signaling.policy_evaluation import evaluate, JUDGES
from cell_signaling.policy_patterns import PATTERNS
from cell_signaling.requirement_demo import sample


class EvaluationTests(unittest.TestCase):
    def test_dispatch(self):
        self.assertEqual(set(JUDGES), set(PATTERNS))
        for req, row in cases():
            with self.subTest(code=req.body['pattern']):
                result = evaluate(req, 'A', [row], AS_OF)
                self.assertEqual(result['outcome'], 'supported')
                self.assertFalse(result['delivery_ready'])
                self.assertEqual(evaluate(req, 'A', [], AS_OF)['outcome'], 'not_established')

    def test_admission(self):
        for req, row in cases():
            for change in (dict(workflow=req.workflow_key('B')), dict(fingerprint='bad'),
                           dict(authoritative=False), dict(reviewed=False), dict(withdrawn=True),
                           dict(received_at=row['valid_until']), dict(sources={}),
                           dict(valid_from='2026-01-01T00:00Z', valid_until=AS_OF)):
                with self.subTest(code=req.body['pattern'], change=change):
                    result = evaluate(req, 'A', [dict(row, **change)], AS_OF)
                    self.assertEqual(result['outcome'], 'not_established')
                    self.assertIn('e1', result['excluded'])

    def test_conflict_and_replay(self):
        req, row = next(cases())
        negative = dict(row, id='e2', facts=dict(row['facts'], parties=[]))
        result = evaluate(req, 'A', [negative, row], AS_OF)
        self.assertEqual(result['outcome'], 'needs_review')
        self.assertEqual(result, evaluate(req, 'A', [row, negative], AS_OF))
        with self.assertRaises(ValueError):
            evaluate(req, 'A', [row, row], AS_OF)
        row['facts'].clear()
        self.assertTrue(result['snapshot']['evidence'][0]['facts'])

    def test_revision_binding(self):
        annual, _ = sample()
        quarterly, _ = sample(3, annual)
        _, row = list(cases())[2]
        row.update(workflow=annual.workflow_key('A'), fingerprint=annual.fingerprint,
                   sources={'review_completion':'log', 'account_inventory':'inventory'})
        self.assertEqual(evaluate(annual, 'A', [row], AS_OF)['outcome'], 'supported')
        self.assertEqual(evaluate(quarterly, 'A', [row], AS_OF)['outcome'], 'not_established')
        row['fingerprint'] = quarterly.fingerprint
        result = evaluate(quarterly, 'A', [row], AS_OF)
        self.assertEqual(result['outcome'], 'not_established')
        self.assertIn('complete window', result['findings'][0]['reason'])

    def test_observed_event_must_predate_receipt(self):
        req, row = list(cases())[2]
        row['received_at'] = '2026-11-01T00:00:00Z'
        with self.assertRaises(ValueError):
            evaluate(req, 'A', [row], AS_OF)
