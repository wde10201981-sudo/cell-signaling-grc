import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from cell_signaling.policy_extraction import ROOT, extract, fixture
from cell_signaling.semantic_benchmark import audited_chat
from cell_signaling.semantic_grounding import calendar_anchor_only, ground_actor
from cell_signaling.semantic_language import normalize, relationships


class Normalization(unittest.TestCase):
    def test_cited_case(self):
        original = dict(activity='activate', prerequisite='Inspection')
        quote = 'Staff may activate only after inspection.'
        result = normalize('P12', quote, original)
        self.assertEqual(result['prerequisite'], 'inspection')
        self.assertEqual(original['prerequisite'], 'Inspection')
        self.assertEqual(relationships('P12', quote, result)[0]['target'], 'inspection')
        for q in ['Only after inspection or approval.', 'Only after successful inspection.']:
            self.assertEqual(normalize('P12', q, original), original)

    def test_trigger(self):
        original = dict(start_event='claim submission', end_event='closure', amount=3, unit='day')
        quote = 'Claims must close files within 3 days of submission.'
        result = normalize('P04', quote, original)
        self.assertEqual(result['start_event'], 'submission')
        self.assertEqual(relationships('P04', quote, result)[0]['type'], 'triggered_by')
        for suffix in ['closure.', 'approval.', 'submission and approval.', 'submission unless waived.']:
            self.assertEqual(normalize('P04', quote.replace('submission.', suffix), original), original)

    def test_object_modifier(self):
        q = 'Every Finance escalation must have at least one lead.'
        self.assertEqual(ground_actor('P01', q, 'Finance'), (None, 'unstated'))
        self.assertEqual(ground_actor('P01', 'Finance must assign a lead.', 'Finance'),
                         ('Finance', 'explicit'))

    def test_anchor(self):
        q = 'IT must inspect reports twice per calendar month beginning January 1 UTC.'
        def ask(role, instructions, data, shape):
            if role == 'extract':
                return dict(items=[dict(pattern=p, statement=q, quote=q) for p in ('P04','P03')],
                            unresolved=[])
            answer = fixture(role, instructions, data, shape)
            if role == 'interpret':
                self.assertEqual(data['item']['pattern'], 'P03')
                answer.update(subject='reports', actor='IT')
                answer['parameters'].update(amount=1, minimum=2, activity='inspect reports')
            return answer
        meta = json.loads((ROOT/'policy_section.json').read_text())
        result = extract(q.encode(), meta, ask, semantic=True)
        self.assertEqual(len(result['candidates']), 1)
        self.assertEqual(result['detection_corrections'][0]['rule'], 'calendar_anchor')
        self.assertFalse(result['delivery_ready'])
        self.assertFalse(calendar_anchor_only(q, []))
        real = q[:-1] + ' and file findings within 2 days.'
        self.assertFalse(calendar_anchor_only(real, [dict(pattern='P03', quote=real)]))

    @patch('cell_signaling.semantic_benchmark.time.sleep')
    def test_consecutive_errors(self, sleep):
        model = Mock(metadata={'model_digest':'abc'})
        model._chat.side_effect = [HTTPError('local', 500, 'failed', {}, None),
                                   ConnectionResetError(), 'ok']
        history = []
        ask = audited_chat(model, history, 'abc')
        self.assertEqual(ask('interpret', '', {}, {}), 'ok')
        self.assertEqual([x['status'] for x in history], ['http_500','reset','ok'])
        self.assertEqual(len({x['call_id'] for x in history}), 1)
        self.assertEqual(model.preflight.call_count, 2)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.5, 1.0])

    @patch('cell_signaling.semantic_benchmark.time.sleep')
    def test_changed_model_stops_retry(self, sleep):
        model = Mock(metadata={'model_digest':'abc'})
        model._chat.side_effect = ConnectionResetError()
        model.preflight.side_effect = lambda: model.metadata.update(model_digest='changed')
        with self.assertRaisesRegex(ValueError, 'Model changed'):
            audited_chat(model, [], 'abc')('interpret', '', {}, {})
        self.assertEqual(model._chat.call_count, 1)
