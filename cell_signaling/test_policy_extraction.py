import json
import unittest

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
