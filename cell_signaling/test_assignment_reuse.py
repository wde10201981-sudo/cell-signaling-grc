"""Characterize genuine reuse and the boundary the current pattern cannot test."""
import copy
import unittest
from cell_signaling.check_assignment_reuse import load_cases, run_probe
from cell_signaling.responsibility_assignment import evaluate


class AssignmentReuseTests(unittest.TestCase):
    def test_ten_assignment_facets_match_without_changing_evaluator(self):
        report = run_probe()
        self.assertEqual(len(report['results']), 10)
        self.assertTrue(report['assignment_checks_match'])
        self.assertTrue(all(r['whole_requirement'] == 'not_evaluated' for r in report['results']))

    def test_business_line_difference_is_not_detected_by_assignment_pattern(self):
        rows = run_probe()['results'][-2:]
        self.assertEqual([r['assignment_facet'] for r in rows], ['supported','supported'])
        self.assertTrue(all(r['business_line_condition'] == 'not_evaluated' for r in rows))

    def test_native_asset_contract_is_not_currently_accepted(self):
        f = load_cases(); p = copy.deepcopy(f['base_packet'])
        p['assets'] = p.pop('accounts')
        with self.assertRaises(ValueError): evaluate(f['rule'],p)

    def test_business_line_fields_cannot_be_silently_discarded(self):
        f = load_cases(); p = copy.deepcopy(f['base_packet'])
        p['parties'][0]['business_line'] = 'Retail Banking'
        with self.assertRaises(ValueError): evaluate(f['rule'],p)
