import copy
import json
import unittest
from pathlib import Path

from cell_signaling.loop_evidence import assess, require_fresh


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
COMPLETED = '2026-11-30T09:00:00Z'


class LoopEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rule = json.loads((EXAMPLES / 'qualified_assignment_rule.json').read_text())
        self.packet = json.loads((EXAMPLES / 'qualified_assignment_input.json').read_text())
        for key in ('subjects', 'assignments', 'eligibility_evidence'):
            self.packet[key] = self.packet[key][:1]
        for key in ('assignments', 'eligibility_evidence'):
            self.packet[key][0]['valid_from'] = '2026-11-30T09:30:00Z'

    def test_single_subject(self):
        self.packet['subjects'] = []
        with self.assertRaises(ValueError):
            assess(self.rule, self.packet)
        packet = json.loads((EXAMPLES / 'qualified_assignment_input.json').read_text())
        with self.assertRaises(ValueError):
            assess(self.rule, packet)

    def test_strict_cutoff_for_both_evidence_types(self):
        require_fresh(assess(self.rule, self.packet), COMPLETED, [])
        for key in ('assignments', 'eligibility_evidence'):
            for field in ('valid_from', 'received_at'):
                with self.subTest(key=key, field=field):
                    packet = copy.deepcopy(self.packet)
                    packet[key][0][field] = '2026-11-30T10:00:00+01:00'
                    with self.assertRaisesRegex(ValueError, 'after completion'):
                        require_fresh(assess(self.rule, packet), COMPLETED, [])

    def test_id_reuse_even_with_new_revision(self):
        earlier = assess(self.rule, self.packet)
        for key in ('assignments', 'eligibility_evidence'):
            packet = copy.deepcopy(self.packet)
            packet[key][0]['id'] += '-new'
            for kind in ('assignments', 'eligibility_evidence'):
                packet[kind][0]['revision'] = '2'
            with self.assertRaisesRegex(ValueError, 'reuses'):
                require_fresh(assess(self.rule, packet), COMPLETED, [earlier])

    def test_incomplete_inventory_and_altered_result(self):
        self.packet['inventory']['complete'] = False
        result = assess(self.rule, self.packet)
        with self.assertRaisesRegex(ValueError, 'complete inventory'):
            require_fresh(result, COMPLETED, [])
        result['full_coverage_supported'] = True
        with self.assertRaisesRegex(ValueError, 'recomputed'):
            require_fresh(result, COMPLETED, [])

    def test_withdrawn_eligibility(self):
        self.packet['eligibility_evidence'][0]['withdrawn'] = True
        with self.assertRaisesRegex(ValueError, 'supported ownership'):
            require_fresh(assess(self.rule, self.packet), COMPLETED, [])
