import unittest

from cell_signaling.policy_time import judge, examples
from cell_signaling.responsibility_assignment import timestamp
from cell_signaling.test_requirements import CASES


class TimeTests(unittest.TestCase):
    now = timestamp('2027-01-01T00:00:00Z')

    def outcome(self, code, params=None, **fields):
        return judge(code, dict(CASES[code], **(params or {})),
                     dict(examples()[code], **fields), self.now)[0]

    def test_examples(self):
        for code in examples():
            self.assertEqual(self.outcome(code), 'supported')

    def test_closed_quarter(self):
        events = ['2026-09-30T23:59:59Z', self.now.isoformat()]
        self.assertEqual(self.outcome('P03', dict(amount=3), events=events), 'gap')
        self.assertEqual(self.outcome('P03', events=events), 'supported')
        self.assertEqual(self.outcome('P03', events=[], complete=False), 'not_established')

    def test_rolling(self):
        params = dict(window='rolling', anchor='as_of', amount=1, unit='day')
        self.assertEqual(self.outcome('P03', params), 'gap')
        self.assertEqual(self.outcome('P03', params, events=[self.now.isoformat()]), 'supported')

    def test_duplicate_instant(self):
        with self.assertRaises(ValueError):
            self.outcome('P03', events=['2026-12-31T00:00:00Z','2026-12-30T19:00:00-05:00'])

    def test_deadlines(self):
        for code in ('P04','P15'):
            self.assertEqual(self.outcome(code, ended_at=None), 'gap')
            self.assertEqual(self.outcome(code, ended_at=None, complete=False), 'not_established')
            self.assertEqual(self.outcome(code, ended_at='2026-12-31T00:00:01Z'), 'gap')
            self.assertEqual(self.outcome(code, ended_at='2026-12-29T00:00:01Z'), 'needs_review')

    def test_retention(self):
        self.assertEqual(self.outcome('P08', ended_at=None), 'supported')
        self.assertEqual(self.outcome('P08', dict(bound='maximum'), ended_at=None), 'gap')
        self.assertEqual(self.outcome('P08', ended_at='2026-12-30T23:59:59Z'), 'gap')

    def test_month_end(self):
        self.assertEqual(self.outcome('P04', dict(unit='month'), started_at='2024-01-31T00:00:00Z',
                                      ended_at='2024-02-29T00:00:00Z'), 'supported')
