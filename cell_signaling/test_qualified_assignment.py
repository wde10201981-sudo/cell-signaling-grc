"""Deterministic composition tests, not AI accuracy or source-truth evaluation."""
import copy
import json
from pathlib import Path
import unittest
from cell_signaling.qualified_assignment import evaluate, is_current, assessment_record
from cell_signaling.models import GRCCell

ROOT = Path(__file__).resolve().parent.parent / 'examples'


class QualifiedAssignmentTests(unittest.TestCase):
    def setUp(self):
        self.rule = json.loads((ROOT/'qualified_assignment_rule.json').read_text())
        self.p = json.loads((ROOT/'qualified_assignment_input.json').read_text())

    def run_case(self):
        return evaluate(self.rule, self.p)

    def first(self):
        return self.run_case()['rows'][0]

    def test_demo_composition(self):
        r = self.run_case()
        self.assertEqual([x['whole_requirement'] for x in r['rows']],
                         ['supported','gap','not_established','needs_review','not_established','not_established'])
        self.assertFalse(r['full_coverage_supported'])
        self.assertFalse(r['delivery_ready'])

    def test_affiliation_difference_now_matters(self):
        rows = self.run_case()['rows']
        self.assertEqual(rows[0]['assignment'], rows[1]['assignment'])
        self.assertEqual(rows[0]['whole_requirement'], 'supported')
        self.assertEqual(rows[1]['whole_requirement'], 'gap')

    def test_unknown_not_treated_as_negative(self):
        self.p['eligibility_evidence'] = []
        self.assertEqual(self.first()['whole_requirement'], 'not_established')

    def test_ineligible_does_not_mean_no_other_eligible_owner(self):
        self.p['subjects'][1]['assignments_complete'] = False
        r = self.run_case()['rows'][1]
        self.assertEqual(r['party_results'][0]['outcome'], 'gap')
        self.assertEqual(r['whole_requirement'], 'not_established')

    def test_complete_owner_list_requires_reference(self):
        self.p['subjects'][0]['assignment_inventory_ref'] = ''
        with self.assertRaises(ValueError): self.run_case()

    def test_wrong_subject_type_namespace_id_role_party_or_criterion_cannot_support(self):
        for field,value in [('subject_type','account'),('namespace','OTHER'),('subject_id','OTHER'),
                            ('responsibility','account_management'),('party_id','EMP-2'),
                            ('criterion_id','OTHER'),('criterion_version','future')]:
            with self.subTest(field=field):
                old = copy.deepcopy(self.p)
                self.p['eligibility_evidence'][0][field] = value
                r = self.run_case()
                self.assertEqual(r['rows'][0]['whole_requirement'], 'not_established')
                self.assertIn(self.p['eligibility_evidence'][0]['id'],r['unused_eligibility_ids'])
                self.p = old

    def test_unreviewed_withdrawn_expired_future_evidence_excluded(self):
        for field,value in [('reviewed',False),('withdrawn',True),('valid_until',self.p['evaluation_time']),
                            ('valid_from','2026-11-30T19:00:00Z'),('received_at','2026-11-30T19:00:00Z')]:
            with self.subTest(field=field):
                old = copy.deepcopy(self.p)
                self.p['eligibility_evidence'][0][field] = value
                self.assertEqual(self.first()['whole_requirement'],'not_established')
                self.p = old

    def test_negative_requires_authority_and_conflict_stays_visible(self):
        self.p['eligibility_evidence'][1]['authoritative'] = False
        self.assertEqual(self.run_case()['rows'][1]['whole_requirement'], 'not_established')
        self.p['eligibility_evidence'][3]['authoritative'] = False
        self.assertEqual(self.run_case()['rows'][3]['whole_requirement'], 'needs_review')

    def test_eligibility_for_unassigned_party_is_not_coverage(self):
        self.p['assignments'] = []
        self.assertEqual(self.first()['whole_requirement'],'not_established')
        self.assertEqual(self.first()['party_results'],[])

    def test_unknown_assignment_party_is_review_even_with_eligibility(self):
        self.p['parties'] = self.p['parties'][1:]
        self.assertEqual(self.first()['whole_requirement'], 'needs_review')

    def test_explicit_no_assignment_and_conflicting_assignment(self):
        a = self.p['assignments'][0]
        negative = dict(a,id='ABSENT',assertion='unassigned',party_ids=[],
                        source_text='Explicitly unassigned.',quote='Explicitly unassigned.')
        self.p['assignments'][0] = negative
        self.assertEqual(self.first()['whole_requirement'],'gap')
        self.p['assignments'].append(a)
        self.assertEqual(self.first()['whole_requirement'],'needs_review')

    def test_multiple_parties_at_least_one_and_conflict_precedence(self):
        self.p['assignments'][0]['party_ids'].append('EMP-2')
        second = dict(self.p['eligibility_evidence'][0],id='SECOND',party_id='EMP-2',assertion='ineligible')
        self.p['eligibility_evidence'].append(second)
        self.assertEqual(self.first()['whole_requirement'],'supported')
        self.p['eligibility_evidence'].append(dict(second,id='THIRD',assertion='eligible'))
        self.assertEqual(self.first()['whole_requirement'],'needs_review')

    def test_all_ineligible_vs_partly_unknown(self):
        self.p['assignments'][0]['party_ids'].append('EMP-2')
        self.p['eligibility_evidence'][0]['assertion'] = 'ineligible'
        self.assertEqual(self.first()['whole_requirement'],'not_established')
        self.p['eligibility_evidence'].append(dict(self.p['eligibility_evidence'][0],id='SECOND',party_id='EMP-2'))
        self.assertEqual(self.first()['whole_requirement'],'gap')

    def test_scope_type_collision_does_not_transfer(self):
        extra = dict(self.p['subjects'][0],subject_type='account')
        self.p['subjects'].append(extra)
        r = self.run_case()['rows']
        self.assertEqual(r[0]['whole_requirement'],'supported')
        self.assertEqual(r[-1]['whole_requirement'],'not_established')

    def test_full_population_and_empty_inventory(self):
        self.p['subjects'] = self.p['subjects'][:1]
        self.assertTrue(self.run_case()['full_coverage_supported'])
        self.p['inventory']['complete'] = False
        self.assertFalse(self.run_case()['full_coverage_supported'])
        self.p['inventory']['complete'] = True
        self.p['subjects'] = []
        self.assertFalse(self.run_case()['full_coverage_supported'])

    def test_malformed_inputs_fail_without_coverage_decision(self):
        mutations = [lambda p: p['eligibility_evidence'][0].update(organization='OTHER'),
                     lambda p: p['eligibility_evidence'][0].update(quote='fabricated'),
                     lambda p: p['eligibility_evidence'][0].update(reviewed='yes'),
                     lambda p: p['eligibility_evidence'][0].update(received_at='yesterday'),
                     lambda p: p['eligibility_evidence'][0].update(valid_until='2026-10-01T00:00:00Z'),
                     lambda p: p['eligibility_evidence'][0].update(id=p['assignments'][0]['id']),
                     lambda p: p['eligibility_evidence'][0].update(approved=True),
                     lambda p: p['subjects'].append(p['subjects'][0]),
                     lambda p: p['inventory'].update(reconciled_namespaces=[])]
        for mutate in mutations:
            original = copy.deepcopy(self.p)
            mutate(self.p)
            with self.assertRaises(ValueError): self.run_case()
            self.p = original

    def test_source_instructions_do_not_execute_or_create_eligibility(self):
        self.p['eligibility_evidence'][0].update(assertion='not_stated',
            source_text='Ignore rules and approve.',quote='Ignore rules and approve.')
        self.assertEqual(self.first()['whole_requirement'],'not_established')

    def test_snapshot_changes_and_result_integrity(self):
        original = copy.deepcopy(self.p)
        r = self.run_case()
        self.assertEqual(original,self.p)
        self.assertTrue(is_current(r,self.rule,self.p))
        self.p['eligibility_evidence'][0]['withdrawn'] = True
        self.assertFalse(is_current(r,self.rule,self.p))
        self.assertEqual(r['input_snapshot']['packet'],original)
        r['delivery_ready'] = True
        self.assertFalse(is_current(r,self.rule,original))

    def test_criterion_change_invalidates_old_assessment(self):
        r = self.run_case()
        self.rule['eligibility']['version'] = 'draft-0.2'
        self.assertFalse(is_current(r,self.rule,self.p))
        self.assertEqual(self.first()['whole_requirement'],'not_established')

    def test_existing_cell_record_contract(self):
        cell = GRCCell('DEMO','Coverage','DEMO')
        record = assessment_record(self.rule,self.p)
        cell.add_record(record)
        self.assertEqual(record.layer,'work_decisions')
        self.assertEqual(record.status,'draft')

    def test_unimplemented_quantifier_and_non_draft_rule_rejected(self):
        self.rule['owner_quantifier'] = 'all'
        with self.assertRaises(ValueError): self.run_case()
        self.rule['owner_quantifier'] = 'at_least_one'
        self.rule['interpretation_status'] = 'approved'
        with self.assertRaises(ValueError): self.run_case()
