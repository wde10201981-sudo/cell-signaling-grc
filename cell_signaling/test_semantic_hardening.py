import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from cell_signaling.policy_extraction import ROOT, extract, fixture, LocalAIError
from cell_signaling.semantic_benchmark import audited_chat, run
from cell_signaling.semantic_grounding import exception_terms, ground_actor, ground_subject


class Hardening(unittest.TestCase):
    def test_actor_isolation(self):
        self.assertEqual(ground_actor('P05', 'The controller must approve refunds.', 'requester'),
                         ('controller', 'explicit'))
        self.assertEqual(ground_actor('P15', 'Communications must notify customers.', 'Operations'),
                         ('Communications', 'explicit'))
        self.assertEqual(ground_actor('P07', 'The backup register must include every dataset '
                                      'from the data catalog.', 'Enterprise Governance'),
                         (None, 'unstated'))
        self.assertEqual(ground_actor('P15', 'Notify Legal.', 'Operations'), (None, 'ambiguous'))

    def test_citations(self):
        self.assertEqual(ground_subject('P09', 'Reserve capacity must be adequate.', 'synthetic'),
                         'Reserve capacity')
        self.assertIsNone(ground_subject('P01', 'Every account needs an owner.', 'count'))
        self.assertEqual(ground_subject('P08', 'Keep the incident report.', 'incident_report'),
                         'incident report')

    def proposal(self, source, codes, expected, parameters):
        def ask(role, instructions, data, shape):
            if role == 'extract':
                self.assertNotIn('metadata', data)
                return dict(items=[dict(statement=source, quote=source, pattern=c) for c in codes],
                            unresolved=[])
            if role == 'interpret':
                self.assertNotIn('metadata', data)
                self.assertNotIn('section_text', data)
                self.assertEqual(data['item']['pattern'], expected)
                return dict(parameters=parameters, evidence_types=[], supporting=[], subject=None,
                            responsible_cell='CELL-003', rationale='Draft.', actor=None)
            return fixture(role, instructions, data, shape)
        meta = json.loads((ROOT/'policy_section.json').read_text())
        result = extract(source.encode(), meta, ask, semantic=True)
        self.assertFalse(result['delivery_ready'])
        return result

    def test_exception(self):
        q = 'Exceptions to ABC-42 require authorization by the board and an expiration date.'
        result = self.proposal(q, ['P05', 'P04'], 'P10',
                               dict(covered_requirement='ABC-42', authority='staff', expiry_required=False))
        row, = result['candidates']
        self.assertEqual(row['actor'], 'board')
        self.assertEqual(row['definition']['parameters'], exception_terms(q))
        self.assertCountEqual(row['definition']['evidence_types'], ['authorization_record','exception_record'])
        self.assertEqual(row['original_evidence_types'], [])
        self.assertIsNone(exception_terms(q + ' Notify Legal.'))
        self.assertIsNone(exception_terms(q.replace('board', 'board or delegate')))

    def test_assignment(self):
        q = 'Every profile must have at least one sponsor.'
        result = self.proposal(q, ['P02'], 'P01', dict(responsibility='sponsor', quantifier='at_least_one'))
        self.assertEqual(result['candidates'][0]['definition']['pattern'], 'P01')
        result = self.proposal('Staff must meet eligibility criterion Z.', ['P02'], None, {})
        self.assertTrue(result['unresolved'])
        self.assertEqual(result['status'], 'needs_follow_up')

    @patch('cell_signaling.semantic_benchmark.time.sleep')
    def test_server_errors(self, sleep):
        def fail(code):
            try:
                raise HTTPError('local', code, 'failed', {}, None)
            except HTTPError as exc:
                raise LocalAIError('server error') from exc
        model = Mock(metadata={'model_digest':'abc'})
        history = []
        ask = audited_chat(model, history, 'abc')
        model._chat.side_effect = lambda *args: fail(500) if len(history) == 1 else 'ok'
        self.assertEqual(ask('review_candidate', '', {}, {}), 'ok')
        self.assertEqual([e['status'] for e in history], ['http_500','ok'])
        for code, attempts in [(500, 3), (400, 1)]:
            history.clear()
            model._chat.side_effect = lambda *args: fail(code)
            with self.assertRaises(LocalAIError):
                ask('extract', '', {}, {})
            self.assertEqual(len(history), attempts)

    def test_partial_no_credit(self):
        model = Mock(metadata={'model_digest':'abc'})
        def chat(role, instructions, data, shape):
            if role == 'review_candidate':
                raise ValueError('failed review')
            return fixture(role, instructions, data, shape)
        model._chat.side_effect = chat
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'results'
            run(model, folder, [dict(id='A', text=(ROOT/'policy_section.txt').read_text(),
                                     expected=[dict(pattern='P01', parameters={}, actor=None)])])
            result = json.loads((folder/'A.json').read_text())
            self.assertEqual(result['score']['matched'], 0)
            self.assertNotIn('report', result)
            self.assertTrue(result['diagnostics']['unverified_outputs'])
            self.assertFalse(result['diagnostics']['delivery_ready'])
