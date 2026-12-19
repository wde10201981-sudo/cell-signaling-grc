import unittest

from cell_signaling import policy_patterns as patterns
from cell_signaling.requirement_demo import sample
from cell_signaling.requirements import Requirement, revision_changes, review_applies
from cell_signaling.assessment_contract import digest

DURATION = dict(amount=1, unit='day')
CASES = {
    'P01': dict(responsibility='owner', quantifier='at_least_one'),
    'P02': dict(responsibility='owner', criterion='business', criterion_version='1',
                definition_fingerprint='a'*64, quantifier='all'),
    'P03': sample()[0].body['parameters'],
    'P04': dict(start_event='opened', end_event='fixed', **DURATION),
    'P05': dict(activity='release', authority='manager', timing='before'),
    'P06': dict(first_role='requester', second_role='approver'),
    'P07': dict(inventory='register', reference_population='discovery'),
    'P08': dict(record_type='logs', start_event='created', bound='minimum', **DURATION),
    'P09': dict(metric='utilization', operator='le', value='90.5', unit='percent'),
    'P10': dict(authority='risk', covered_requirement='R1', expiry_required=True),
    'P11': dict(prohibited_activity='sharing'),
    'P12': dict(activity='deploy', prerequisite='test'),
    'P13': dict(taxonomy='data', taxonomy_version='1', category='internal'),
    'P14': dict(attribute='exposure', operator='eq', expected='public', target_requirement='R2'),
    'P15': dict(trigger='incident', recipient='security', **DURATION),
}


class Contracts(unittest.TestCase):
    def setUp(self):
        self.first, self.doc = sample()
        self.next, self.doc2 = sample(3, self.first)

    def test_catalog(self):
        self.assertEqual(set(patterns.PATTERNS), set(CASES))
        for key, params in CASES.items():
            with self.subTest(key=key):
                patterns.validate(key, params)
                for field in params:
                    missing = params.copy()
                    del missing[field]
                    for malformed in (missing, dict(params, **{field: None}), dict(params, extra=1)):
                        with self.assertRaises(ValueError):
                            patterns.validate(key, malformed)

    def test_wrong_values(self):
        for code, key, value in [('P03','minimum',True), ('P04','amount',0), ('P04','unit','fortnight'),
                                 ('P06','first_role','APPROVER'), ('P09','value','NaN'),
                                 ('P09','value',1.1), ('P10','expiry_required',1),
                                 ('P02','definition_fingerprint','short')]:
            with self.subTest(code=code, key=key), self.assertRaises(ValueError):
                patterns.validate(code, dict(CASES[code], **{key:value}))

    def test_source_and_intake(self):
        b = self.first.body
        for change in (dict(source=dict(b['source'], quote='Invented')), dict(revision=True),
                       dict(scope={}), dict(evidence_types=[]), dict(controls=['a','a']),
                       dict(approved=True), dict(catalog='future'), dict(responsible_cell='other'),
                       dict(pattern='P16'), dict(effective_at='2026-01-01'),
                       dict(pattern='P14', parameters=dict(CASES['P14'], target_requirement=b['id']))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Requirement(dict(b, **change), self.doc)
        with self.assertRaises(ValueError):
            Requirement(b, self.doc2)

    def test_detached_snapshots_and_reference_order(self):
        b = self.first.body
        b['evidence_types'].reverse()
        snapshot = Requirement(b, self.doc)
        b['parameters']['amount'] = 99
        snapshot.record().data.clear()
        self.assertEqual(snapshot, self.first)
        self.assertEqual(snapshot.fingerprint, digest(self.first.body))
        self.assertEqual(snapshot.record().status, 'draft')
        self.assertEqual(snapshot.record().layer, 'governance_obligations')

    def test_workflow_and_revision(self):
        self.assertEqual(self.first.workflow_key('A'), self.next.workflow_key('A'))
        self.assertNotEqual(self.first.workflow_key('A'), self.first.workflow_key('B'))
        self.assertIn('parameters', revision_changes(self.first, self.next))
        for change in (dict(id='OTHER'), dict(organization='OTHER'), dict(revision=3),
                       dict(previous='b'*64), dict(effective_at=self.first.body['effective_at'])):
            with self.assertRaises(ValueError):
                revision_changes(self.first, Requirement(dict(self.next.body, **change), self.doc2))

    def test_review_boundary(self):
        review = dict(fingerprint=self.first.fingerprint, decision='approved', cell='CELL-001',
                      actor='Alice', reason='Reviewed', at='2026-02-01T00:00:00Z')
        when = self.next.body['effective_at']
        self.assertTrue(review_applies(self.first, review, when))
        self.assertFalse(review_applies(self.next, review, when))
        self.assertFalse(review_applies(self.first, review, self.first.body['effective_at']))
        for change in (dict(decision='rejected'), dict(cell='CELL-002')):
            self.assertFalse(review_applies(self.first, dict(review, **change), when))

    def test_effective_revision_checks_whole_chain(self):
        from cell_signaling.requirements import effective_revision
        history = [self.first, self.next]
        self.assertIsNone(effective_revision(history, '2025-12-01T00:00:00Z'))
        self.assertEqual(effective_revision(history, '2026-12-31T23:59:59Z'), self.first)
        self.assertEqual(effective_revision(history, '2026-12-31T18:00:00-06:00'), self.next)
        for invalid in ([], [self.next], history + [self.next]):
            with self.assertRaises(ValueError):
                effective_revision(invalid, '2027-01-01T00:00:00Z')
