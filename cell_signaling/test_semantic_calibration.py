import json
import unittest
from unittest.mock import Mock, patch

from cell_signaling.policy_extraction import ROOT, extract, fixture, extraction_request
from cell_signaling.semantic_benchmark import audited_chat, load_cases
from cell_signaling.semantic_language import actor_is_unstated, normalize, relationships
from cell_signaling.policy_patterns import validate


class Calibration(unittest.TestCase):
    def test_corpora(self):
        defaults = json.loads((ROOT/'pattern_parameters.json').read_text())
        seen = set()
        for name, count in [('regression', 25), ('development', 50), ('holdout', 100)]:
            rows = load_cases(name)
            self.assertEqual(len(rows), count)
            for case in rows:
                for key in ('id', 'text'):
                    self.assertNotIn(case[key], seen)
                    seen.add(case[key])
                for item in case['expected']:
                    code = item['pattern']
                    validate(code, {**defaults[code], **item['parameters']})
                    self.assertIn(item['actor'] or '', case['text'])

    def review(self, **changes):
        def ask(role, instructions, data, schema):
            answer = fixture(role, instructions, data, schema)
            if role == 'review_candidate':
                answer.update(changes)
            if role == 'interpret':
                self.assertNotIn('dependencies', schema['properties'])
            return answer
        return extract((ROOT/'policy_section.txt').read_bytes(),
                       json.loads((ROOT/'policy_section.json').read_text()), ask, semantic=True)

    def test_observation(self):
        result = self.review(observations=['Consistent'], warnings=['Check wording'], questions=['Who?'])
        self.assertEqual(result['status'], 'expert_review_required')
        self.assertFalse(result['delivery_ready'])
        row = result['candidates'][0]
        self.assertEqual(row['actor_status'], 'unstated')
        self.assertIsNone(row['obligation_actor'])
        self.assertEqual(row['required_role'], 'owner')
        self.assertEqual(row['suggested_dependencies'], [])

    def test_block(self):
        self.assertEqual(self.review(blocking_findings=['Wrong actor'])['status'], 'needs_follow_up')

    def test_cues(self):
        self.assertEqual(normalize('P03', 'every rolling 30-day period', {}),
                         dict(window='rolling', unit='day', amount=30, anchor='as_of'))
        self.assertEqual(normalize('P03', 'monthly or quarterly', {}), {})
        self.assertEqual(normalize('P03', 'each calendar month', {})['amount'], 1)
        self.assertEqual(normalize('P09', 'defects must not exceed 2 percent', {})['operator'], 'le')
        self.assertEqual(normalize('P10', 'Exceptions to LOG-8', {})['covered_requirement'], 'LOG-8')

    def test_actor_cues(self):
        self.assertTrue(actor_is_unstated('P01', 'Each asset must have exactly one owner.'))
        self.assertFalse(actor_is_unstated('P01', 'IT must assign each asset an owner.'))
        self.assertFalse(actor_is_unstated('P13', 'Files must be classified as private by IT.'))
        self.assertFalse(actor_is_unstated('P15', 'IT must notify Legal.'))

    def test_direction(self):
        q = 'Payments require approval before disbursement.'
        self.assertEqual(relationships('P05', q, dict(timing='before')),
                         [dict(type='precedes', target='disbursement', quote=q)])
        self.assertEqual(relationships('P04', 'correct within 5 days of receipt',
                                       dict(start_event='correct')), [])
        self.assertEqual(relationships('P12', 'only after a test',
                                       dict(prerequisite='test'))[0]['type'], 'requires')

    @patch('cell_signaling.semantic_benchmark.time.sleep')
    @patch('cell_signaling.policy_extraction.local_request')
    def test_retry(self, request, sleep):
        model = Mock(metadata={'model_digest':'abc'})
        model._chat.side_effect = lambda *args: extraction_request('/api/chat', {})
        history = []
        ask = audited_chat(model, history, 'abc')
        request.side_effect = [ConnectionResetError(), 'ok']
        self.assertEqual(ask('extract', '', {}, {}), 'ok')
        self.assertEqual(history[0]['call_id'], history[1]['call_id'])
        self.assertEqual([r['status'] for r in history], ['reset', 'ok'])
        request.side_effect = ConnectionResetError()
        with self.assertRaises(ValueError):
            ask('extract', '', {}, {})
        self.assertEqual(len(history), 5)
        request.side_effect = ValueError('bad schema')
        with self.assertRaises(ValueError):
            ask('extract', '', {}, {})
        self.assertEqual(len(history), 6)
