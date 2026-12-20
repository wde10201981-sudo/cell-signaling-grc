import unittest

from cell_signaling.policy_conditions import examples, judge
from cell_signaling.responsibility_assignment import timestamp
from cell_signaling.test_requirements import CASES


class ConditionTests(unittest.TestCase):
    def check(self, code, outcome, changes=None, **facts):
        result, reason = judge(code, dict(CASES[code], **(changes or {})),
                               dict(examples()[code], **facts), timestamp('2027-01-01T00:00:00Z'))
        self.assertEqual(result, outcome)
        self.assertTrue(reason)

    def test_examples_and_closed_shapes(self):
        for code in examples():
            with self.subTest(code=code):
                self.check(code, 'supported')
                with self.assertRaises(ValueError):
                    self.check(code, 'supported', extra=True)

    def test_inventory(self):
        self.check('P07', 'gap', recorded=[])
        self.check('P07', 'not_established', recorded=[], inventory_complete=False)
        self.check('P07', 'not_established', expected=[])
        self.check('P07', 'not_established', reference_complete=False)
        with self.assertRaises(ValueError):
            self.check('P07', 'gap', recorded=['A','A'])

    def test_threshold(self):
        self.check('P09', 'gap', value='90.50000000000000001')
        self.check('P09', 'not_established', unit='fraction')
        for op in ('lt', 'gt', 'eq', 'le', 'ge'):
            self.check('P09', 'gap' if op in ('lt','gt') else 'supported', {'operator':op})
        for invalid in (True, 9.2, 'NaN'):
            with self.assertRaises(ValueError):
                self.check('P09', 'gap', value=invalid)

    def test_prohibition(self):
        self.check('P11', 'gap', observed=True, complete=False)
        self.check('P11', 'not_established', complete=False)
        with self.assertRaises(ValueError):
            self.check('P11', 'gap', observed=1)

    def test_dependency(self):
        self.check('P12', 'gap', passed_at=None)
        self.check('P12', 'not_established', passed_at=None, complete=False)
        self.check('P12', 'needs_review', passed_at='2026-12-01T03:00:00+01:00')
        self.check('P12', 'gap', passed_at='2026-12-01T03:00:00Z')
        self.check('P12', 'not_established', activity_at='2028-01-01T00:00:00Z')

    def test_classification(self):
        self.check('P13', 'not_established', taxonomy_version='2')
        self.check('P13', 'gap', category='public')

    def test_applicability(self):
        self.check('P14', 'not_established', attribute='other')
        self.check('P14', 'not_applicable', value='private')
        self.check('P14', 'supported', {'operator':'ne'}, value='private')
