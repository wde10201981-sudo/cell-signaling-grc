"""Fingerprint coverage for the standalone synthetic intake rule; no model calls."""
import copy
import json
from pathlib import Path
import unittest
from cell_signaling.qualified_assignment import definition_fingerprint

ROOT = Path(__file__).resolve().parents[1]

class IntakeRuleTests(unittest.TestCase):
    def setUp(self):
        self.rule = json.loads((ROOT / 'examples/intake_v1/rule.json').read_text())
        self.decision = next(d for d in json.loads((ROOT / 'examples/intake_v1/reviewer/decisions.json').read_text())['decisions'] if d['id'] == 'D7')

    def test_stored_fingerprint_uses_existing_implementation(self):
        self.assertEqual(self.rule['eligibility']['definition_fingerprint'], definition_fingerprint(self.rule))

    def test_description_and_conditions_match_operator_d7(self):
        c = self.rule['eligibility']
        self.assertEqual(c['description'], self.decision['decision_text'])
        self.assertEqual(c['test_conditions'][:3], self.decision['conditions'])
        self.assertEqual(json.loads(c['test_conditions'][3].split(': ', 1)[1]), self.decision['recognized_lines_of_business'])

    def test_recognized_list_change_changes_fingerprint(self):
        changed = copy.deepcopy(self.rule)
        changed['eligibility']['test_conditions'][3] = 'recognized_lines_of_business: ["Commercial Banking"]'
        self.assertNotEqual(definition_fingerprint(changed), definition_fingerprint(self.rule))

    def test_each_d7_condition_change_changes_fingerprint(self):
        for i in range(3):
            with self.subTest(condition=i):
                changed = copy.deepcopy(self.rule)
                changed['eligibility']['test_conditions'][i] += ' CHANGED'
                self.assertNotEqual(definition_fingerprint(changed), definition_fingerprint(self.rule))

if __name__ == '__main__':
    unittest.main()
