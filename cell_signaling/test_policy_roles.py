import unittest

from cell_signaling.policy_roles import examples, judge
from cell_signaling.responsibility_assignment import timestamp
from cell_signaling.test_requirements import CASES

NOW = timestamp('2027-01-01T00:00Z')


class RolePatterns(unittest.TestCase):
    def check(self, code, expected, params=None, **fields):
        facts = dict(examples()[code], **fields)
        result = judge(code, dict(CASES[code], **(params or {})), facts, NOW)
        self.assertEqual(result[0], expected)

    def test_examples(self):
        for code in examples():
            self.check(code, 'supported')

    def test_assignment(self):
        self.check('P01', 'not_established', parties=[], complete=False)
        self.check('P01', 'gap', parties=[])
        self.check('P01', 'gap', {'quantifier':'exactly_one'}, parties=['A','B'], complete=False)
        self.check('P01', 'not_established', {'quantifier':'exactly_one'}, complete=False)
        with self.assertRaises(ValueError):
            self.check('P01', 'supported', parties=['A','A'])

    def test_eligibility(self):
        self.check('P02', 'not_established', definition_fingerprint='b'*64)
        self.check('P02', 'not_established', eligibility={'A': None})
        self.check('P02', 'gap', eligibility={'A': False}, complete=False)
        self.check('P02', 'supported', {'quantifier':'at_least_one'}, complete=False)

    def test_approval(self):
        self.check('P05', 'gap', approved_at=None)
        self.check('P05', 'not_established', approved_at=None, complete=False)
        self.check('P05', 'gap', approved_at='2026-01-02T00:00Z')
        self.check('P05', 'supported', {'timing':'after'}, approved_at='2026-01-03T00:00Z')

    def test_separation(self):
        self.check('P06', 'gap', second=['A'], complete=False)
        self.check('P06', 'not_established', second=[])

    def test_exception(self):
        self.check('P10', 'gap', expires='2027-01-01T00:00Z')
        self.check('P10', 'gap', expires=None)
        self.check('P10', 'supported', {'expiry_required':False}, expires=None)
        self.check('P10', 'not_established', covered_requirement='R2')
