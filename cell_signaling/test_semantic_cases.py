"""Validate the benchmark answer key independently of model output."""
import json
from pathlib import Path
import unittest

from cell_signaling.policy_patterns import PATTERNS, validate


class BenchmarkIntegrity(unittest.TestCase):
    def test_corpus(self):
        examples = Path(__file__).resolve().parents[1] / 'examples'
        cases = json.loads((examples / 'semantic_cases.json').read_text(encoding='utf-8'))
        defaults = json.loads((examples / 'pattern_parameters.json').read_text(encoding='utf-8'))
        self.assertEqual(len(cases), 25)
        for field in ('id', 'text'):
            self.assertEqual(len({case[field] for case in cases}), len(cases))
        self.assertEqual({r['pattern'] for c in cases for r in c['expected']}, set(PATTERNS))
        self.assertGreaterEqual(sum(len(c['expected']) > 1 for c in cases), 5)
        for case in cases:
            with self.subTest(case=case['id']):
                self.assertEqual(set(case), {'id', 'text', 'expected'})
                self.assertTrue(case['expected'])
                self.assertTrue(case['text'].strip())
                for item in case['expected']:
                    self.assertEqual(set(item), {'pattern', 'parameters', 'actor'})
                    code, actor = item['pattern'], item['actor']
                    validate(code, {**defaults[code], **item['parameters']})
                    if code == 'P15':
                        self.assertTrue(actor)
                    if actor is not None:
                        self.assertIn(actor, case['text'])
                    if code == 'P02':
                        self.assertRegex(case['text'], r'\b[0-9a-f]{64}\b')
