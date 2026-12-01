"""Regression checks for eligibility definition binding; no model calls."""
import copy
import hashlib
import json
from pathlib import Path
import unittest

from cell_signaling.qualified_assignment import definition_fingerprint, evaluate

ROOT = Path(__file__).resolve().parent.parent / 'examples'


class DefinitionBindingTests(unittest.TestCase):
    def setUp(self):
        self.rule = json.loads((ROOT/'qualified_assignment_rule.json').read_text())
        self.packet = json.loads((ROOT/'qualified_assignment_input.json').read_text())

    def result(self):
        return evaluate(self.rule, self.packet)

    def assert_old_evidence_unused(self):
        result = self.result()
        self.assertTrue(all(row['eligibility'] == 'not_established' for row in result['rows']))
        self.assertTrue(all(row['whole_requirement'] == 'not_established' for row in result['rows']))
        self.assertEqual(set(result['unused_eligibility_ids']),
                         {e['id'] for e in self.packet['eligibility_evidence']})
        self.assertFalse(result['full_coverage_supported'])

    def test_report_reproduction_description_and_reference_change(self):
        self.rule['eligibility'].update(description='Must be a board member.',
                                        definition_ref='different-definition')
        self.assert_old_evidence_unused()

    def test_description_only_change_invalidates_positive_and_negative_evidence(self):
        self.rule['eligibility']['description'] += ' Extra condition.'
        self.assert_old_evidence_unused()

    def test_reference_only_change_invalidates_positive_and_negative_evidence(self):
        self.rule['eligibility']['definition_ref'] += '/new'
        self.assert_old_evidence_unused()

    def test_matching_fingerprint_preserves_all_six_results(self):
        expected = definition_fingerprint(self.rule)
        self.assertEqual(self.rule['eligibility']['definition_fingerprint'], expected)
        self.assertTrue(all(e['definition_fingerprint'] == expected for e in self.packet['eligibility_evidence']))
        self.assertEqual([r['whole_requirement'] for r in self.result()['rows']],
                         ['supported','gap','not_established','needs_review','not_established','not_established'])

    def test_missing_fingerprint_is_unused_not_processing_failure(self):
        for e in self.packet['eligibility_evidence']:
            del e['definition_fingerprint']
        self.assert_old_evidence_unused()

    def test_different_criterion_fingerprint_is_unused(self):
        other = copy.deepcopy(self.rule)
        other['eligibility']['id'] = 'different-criterion'
        for e in self.packet['eligibility_evidence']:
            e['definition_fingerprint'] = definition_fingerprint(other)
        self.assert_old_evidence_unused()

    def test_test_conditions_change_invalidates_old_evidence(self):
        self.rule['eligibility']['test_conditions'].append('Requires board approval.')
        self.assert_old_evidence_unused()

    def test_recomputed_criterion_hash_does_not_relabel_old_evidence(self):
        self.rule['eligibility']['description'] = 'Requires new qualifications.'
        self.rule['eligibility']['definition_fingerprint'] = definition_fingerprint(self.rule)
        self.assert_old_evidence_unused()

    def test_stale_criterion_hash_cannot_accept_evidence_even_with_fresh_evidence_hash(self):
        self.rule['eligibility']['description'] += ' Changed.'
        fresh = definition_fingerprint(self.rule)
        for e in self.packet['eligibility_evidence']:
            e['definition_fingerprint'] = fresh
        self.assert_old_evidence_unused()

    def test_null_empty_or_wrong_hash_is_unused(self):
        for value in (None, '', 'incorrect'):
            with self.subTest(value=value):
                for e in self.packet['eligibility_evidence']:
                    e['definition_fingerprint'] = value
                self.assert_old_evidence_unused()

    def test_canonical_encoding_is_repeatable_and_binds_exact_text(self):
        c = self.rule['eligibility']
        payload = {'id':c['id'],'version':c['version'],'description':c['description'],
                   'definition_ref':c['definition_ref'],
                   'test_conditions':{'criterion_conditions':c['test_conditions'],
                                      'responsibility':self.rule['responsibility'],
                                      'owner_quantifier':self.rule['owner_quantifier']}}
        expected = hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',', ':'),
                                             ensure_ascii=True,allow_nan=False).encode('utf-8')).hexdigest()
        self.assertEqual(definition_fingerprint(self.rule),expected)
        reversed_rule = dict(reversed(list(self.rule.items())))
        reversed_rule['eligibility'] = dict(reversed(list(c.items())))
        self.assertEqual(definition_fingerprint(reversed_rule),expected)
        for field in ('id','version','description','definition_ref'):
            variant = copy.deepcopy(self.rule)
            variant['eligibility'][field] += ' '
            self.assertNotEqual(definition_fingerprint(variant),expected)
        for field in ('responsibility','owner_quantifier'):
            variant = copy.deepcopy(self.rule);variant[field] += '-changed'
            self.assertNotEqual(definition_fingerprint(variant),expected)
        variant = copy.deepcopy(self.rule)
        variant['eligibility']['test_conditions'].reverse()
        self.assertNotEqual(definition_fingerprint(variant),expected)

    def test_wrong_fingerprint_does_not_create_a_false_conflict(self):
        bad = copy.deepcopy(self.packet['eligibility_evidence'][0])
        bad.update(id='OLD-INELIGIBILITY',assertion='ineligible',
                   source_text='Ineligible under an old definition.',quote='Ineligible under an old definition.',
                   definition_fingerprint='old-definition')
        self.packet['eligibility_evidence'].append(bad)
        result = self.result()
        self.assertEqual(result['rows'][0]['whole_requirement'],'supported')
        self.assertIn(bad['id'], result['unused_eligibility_ids'])

    def test_evaluate_does_not_mutate_rule_or_stamp_missing_evidence(self):
        del self.packet['eligibility_evidence'][0]['definition_fingerprint']
        before = copy.deepcopy((self.rule,self.packet))
        self.result()
        self.assertEqual((self.rule,self.packet),before)
