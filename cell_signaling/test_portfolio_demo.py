from collections import Counter
import unittest

from cell_signaling.policy_evaluation import evaluate
from cell_signaling.portfolio_demo import AS_OF, CODES, rows


class PortfolioFixtures(unittest.TestCase):
    def test_distinct_workflows_and_evidence(self):
        records = list(rows(2))
        self.assertEqual(len(records), 20)
        self.assertEqual(len({r.workflow_key(s) for r, s, _ in records}), 20)
        ids = [e['id'] for _, _, evidence in records for e in evidence]
        self.assertEqual(len(set(ids)), len(ids))
        for i in range(2):
            subject = f'ASSET-{i:06d}'
            actual = {r.body['pattern']: evaluate(r, s, ev, AS_OF)['outcome']
                      for r, s, ev in records if s == subject}
            self.assertEqual(set(actual), set(CODES))
            self.assertEqual(Counter(actual.values()),
                             Counter(supported=7, gap=1, not_established=1, needs_review=1))

    def test_asset_count(self):
        for n in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                next(rows(n))

    def test_evidence_not_shared(self):
        records = iter(rows(2))
        _, _, evidence = next(records)
        evidence[0]['facts']['parties'].clear()
        for req, subject, other in records:
            if req.body['pattern'] == 'P01':
                self.assertEqual(other[0]['facts']['parties'], ['A'])
                return
        self.fail('Missing second asset')
