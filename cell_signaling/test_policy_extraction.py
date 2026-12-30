import json
import unittest
from unittest.mock import patch
from cell_signaling.policy_extraction import LocalAIError, extraction_request

from cell_signaling.policy_extraction import ROOT, extract, fixture, LocalOllama
from cell_signaling.requirements import Requirement


class PolicyExtractionTests(unittest.TestCase):
    def setUp(self):
        self.raw = (ROOT/'policy_section.txt').read_bytes()
        self.meta = json.loads((ROOT/'policy_section.json').read_text())

    def altered(self, stage, change):
        def ask(role, instructions, data, shape):
            result = fixture(role, instructions, data, shape)
            if role == stage:
                change(result)
            return result
        return extract(self.raw, self.meta, ask)

    def test_mock_local_transport(self):
        roles = []
        def transport(path, payload=None):
            if path == '/api/tags':
                return dict(models=[dict(name='qwen3:8b', digest='local')])
            if path == '/api/show':
                return {}
            if path == '/api/version':
                return dict(version='test')
            data = json.loads(payload['messages'][1]['content'])
            role = 'challenge' if 'candidates' in data else 'interpret' if 'item' in data else 'extract'
            roles.append(role)
            result = fixture(role, '', data, payload['format'])
            return dict(model='qwen3:8b', done=True, done_reason='stop', prompt_eval_count=100,
                        eval_count=50, message=dict(role='assistant', content=json.dumps(result)))
        model = LocalOllama(transport)
        model.preflight()
        report = extract(self.raw, self.meta, model._chat)
        self.assertEqual(roles, ['extract','interpret','interpret','challenge'])
        self.assertFalse(report['delivery_ready'])
        self.assertEqual(report['status'], 'expert_review_required')
        for row in report['candidates']:
            req = Requirement(row['definition'], self.raw)
            self.assertEqual(req.fingerprint, row['fingerprint'])
            self.assertEqual(req.record().status, 'draft')

    def test_unsupported_or_disputed(self):
        for stage, fields in [('extract',dict(items=[])), ('extract',dict(unresolved=['unclear'])),
                              ('challenge',dict(verdict='dispute')), ('challenge',dict(omissions=['review']))]:
            self.assertEqual(self.altered(stage, lambda r:r.update(fields))['status'], 'needs_follow_up')

    def test_bad_proposals(self):
        for stage, change in [
            ('extract', lambda r:r['items'][0].update(quote='invented')),
            ('extract', lambda r:r['items'].append(r['items'][0])),
            ('interpret', lambda r:r.update(approved=True)),
            ('interpret', lambda r:r.update(responsible_cell='unknown')),
            ('interpret', lambda r:r.update(parameters={})),
            ('challenge', lambda r:r.update(verdict='approved'))]:
            with self.assertRaises(ValueError):
                self.altered(stage, change)

    def test_input_budget(self):
        with self.assertRaises(ValueError):
            extract(b'x'*4001, self.meta, fixture)

    def test_combined_monthly_proposal_despite_challenger_agreement(self):
        def ask(role, instructions, data, shape):
            answer = fixture(role, instructions, data, shape)
            if role == 'extract':
                answer['items'].pop(0)
                answer['items'][0]['statement'] = self.raw.decode().strip()
            if role == 'interpret':
                answer['parameters']['amount'] = 1
            return answer
        report = extract(self.raw, self.meta, ask)
        self.assertEqual(report['challenge']['verdict'], 'agree')
        self.assertEqual(report['status'], 'needs_follow_up')
        self.assertEqual(len(report['validation_issues']), 2)
        self.assertFalse(report['delivery_ready'])


    def test_live_v2_diagnostic(self):
        def ask(role, instructions, data, shape):
            answer = fixture(role, instructions, data, shape)
            if role == 'interpret':
                if data['item']['pattern'] == 'P03':
                    self.assertEqual(shape['properties']['parameters']['properties']['anchor']['enum'],
                                     ['January 1 UTC'])
                    answer['parameters']['anchor'] = '2026-01-01T00:00:00Z'
                else:
                    answer['evidence_types'].append('review_schedule')
            return answer
        result = extract(self.raw, self.meta, ask)
        issues = ' '.join(result['validation_issues'])
        self.assertIn('anchor', issues)
        self.assertIn('review schedule', issues)
        self.assertNotIn('three months', issues)
        self.assertEqual(result['status'], 'needs_follow_up')

    def test_questions_separate_from_omissions(self):
        report = self.altered('challenge', lambda r:r.update(questions=['What review criteria?']))
        self.assertEqual(report['status'], 'expert_review_required')
        self.assertFalse(report['delivery_ready'])


    def test_v3_plural_schedule_and_dependency(self):
        def ask(role, instructions, data, shape):
            answer = fixture(role, instructions, data, shape)
            if role == 'interpret' and data['item']['pattern'] == 'P01':
                answer.update(evidence_types=['assignment records', 'review schedules'],
                              dependencies=['account ownership records', 'review schedule records'])
            return answer
        report = extract(self.raw, self.meta, ask)
        self.assertEqual(report['status'], 'needs_follow_up')
        self.assertEqual(len(report['validation_issues']), 2)
        self.assertIn('P01 evidence', report['validation_issues'][0])
        self.assertIn('P01 dependencies', report['validation_issues'][1])

    def test_schedule_variants_and_frequency_scope(self):
        for value in ['REVIEW-SCHEDULES', 'review   schedule records', 'review_schedule']:
            report = self.altered('interpret', lambda r:r['evidence_types'].append(value))
            self.assertEqual(len(report['validation_issues']), 1)
            self.assertIn('P01', report['validation_issues'][0])


class ResetTests(unittest.TestCase):
    @patch('cell_signaling.policy_extraction.time.sleep')
    @patch('cell_signaling.policy_extraction.local_request')
    def test_metadata_retry(self, request, sleep):
        from urllib.error import URLError
        wrapped = LocalAIError('unreachable')
        wrapped.__cause__ = URLError(ConnectionResetError())
        request.side_effect = [ConnectionResetError(), wrapped, {'version':'ok'}]
        self.assertEqual(extraction_request('/api/version'), {'version':'ok'})
        self.assertEqual(sleep.call_count, 2)

    @patch('cell_signaling.policy_extraction.time.sleep')
    @patch('cell_signaling.policy_extraction.local_request', side_effect=ConnectionResetError)
    def test_bounded_and_no_chat_replay(self, request, sleep):
        for path, count in [('/api/tags',3),('/api/show',3),('/api/chat',1)]:
            request.reset_mock()
            with self.assertRaisesRegex(LocalAIError, path):
                extraction_request(path)
            self.assertEqual(request.call_count, count)
