import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cell_signaling.policy_extraction import extract, ROOT, fixture
from cell_signaling.semantic_benchmark import run, score
from cell_signaling.semantic_rules import validate


class SemanticTests(unittest.TestCase):
    raw = (ROOT/'policy_section.txt').read_bytes()
    meta = json.loads((ROOT/'policy_section.json').read_text())

    def test_mixed_evidence(self):
        def mixed(role, instructions, data, shape):
            answer = fixture(role, instructions, data, shape)
            if role == 'interpret' and data['item']['pattern'] == 'P03':
                answer['evidence_types'].append('assignment_record')
            return answer
        result = extract(self.raw, self.meta, mixed, semantic=True)
        self.assertEqual(result['status'], 'needs_follow_up')
        self.assertTrue(result['candidates'][1]['validation_issues'])

    def test_single_dispute_blocks_section(self):
        def dispute(role, instructions, data, shape):
            answer = fixture(role, instructions, data, shape)
            if role == 'review_candidate' and data['candidate']['definition']['pattern'] == 'P01':
                answer['verdict'] = 'dispute'
            return answer
        result = extract(self.raw, self.meta, dispute, semantic=True)
        self.assertEqual(result['status'], 'needs_follow_up')
        self.assertFalse(result['delivery_ready'])

    def test_wrong_notification_unit(self):
        issues = validate('P15', ['notification_record','trigger_record'], [], [], 'Operations',
                          'Operations must notify Legal within 24 hours of deployment.',
                          dict(amount=24, unit='day', trigger='deployment', recipient='Legal'))
        self.assertTrue(any('Duration' in s for s in issues))

    def test_score_no_double_credit(self):
        expected = dict(pattern='P01', parameters={}, actor=None)
        row = dict(definition=expected, actor=None)
        self.assertEqual(score([expected], [row,row])['errors'], [['P01','extra']])

    def test_failure_counted_and_key_withheld(self):
        class Fake:
            metadata = {'model_digest':'test'}
            calls = []
            def preflight(self):
                pass
            def _chat(self, role, instructions, data, shape):
                assert 'hidden-key' not in json.dumps(data)
                raise ValueError('invalid output')
        with TemporaryDirectory() as d:
            result = run(Fake(), Path(d)/'run', [dict(id='A', text='Synthetic clause',
                         expected=[dict(pattern='hidden-key', actor=None, parameters={})])])
            self.assertEqual(result['counts']['failed'], 1)
            self.assertEqual(result['field_recall'], 0)
