"""Evaluate synthetic facts using the existing qualified assignment rule."""
from collections import Counter
import unittest

from cell_signaling.fleet_data import baseline, repair, terminate, SHARED_PARTY
from cell_signaling.loop_evidence import require_fresh
from cell_signaling.loop_example import at, rule
from cell_signaling.qualified_assignment import evaluate


class FleetDataTests(unittest.TestCase):
    def test_termination_and_recovery_across_all_affected_assets(self):
        policy = rule()
        counts = Counter()
        ids = set()
        for i in range(47):
            with self.subTest(asset=i):
                original = baseline(i)
                before = evaluate(policy, original)
                self.assertTrue(before['full_coverage_supported'])
                changed = terminate(original, SHARED_PARTY, at(2))
                after = evaluate(policy, changed)
                outcome = after['rows'][0]['whole_requirement']
                counts[outcome] += 1
                expected = ('supported' if i < 12 else 'gap' if i < 37 else
                            'not_established' if i < 44 else 'needs_review')
                self.assertEqual(outcome, expected)
                restored = repair(changed, at(4))
                result = evaluate(policy, restored)
                require_fresh(result, at(3), [before, after])
                self.assertEqual(original, before['input_snapshot']['packet'])
                self.assertEqual(changed, after['input_snapshot']['packet'])
                for snapshot in (original, restored):
                    for record in snapshot['assignments'] + snapshot['eligibility_evidence']:
                        self.assertNotIn(record['id'], ids)
                        ids.add(record['id'])
        self.assertEqual(counts, dict(supported=12, gap=25, not_established=7, needs_review=3))

    def test_unrelated_owners_and_independent_snapshots(self):
        first = baseline(47)
        other = baseline(99999)
        self.assertEqual(other['subjects'][0]['subject_id'], 'ASSET-099999')
        self.assertNotEqual(first['parties'], other['parties'])
        with self.assertRaises(ValueError):
            terminate(first, SHARED_PARTY, at(2))
        first['inventory']['reconciled_namespaces'].clear()
        first['assignments'][0]['party_ids'].clear()
        self.assertTrue(evaluate(rule(), baseline(47))['full_coverage_supported'])
        self.assertTrue(evaluate(rule(), other)['full_coverage_supported'])

    def test_outcomes_follow_evidence_even_if_asset_indices_stay_the_same(self):
        complete = baseline(37)
        complete['subjects'][0]['assignments_complete'] = True
        independent = baseline(44)
        independent['eligibility_evidence'].pop()
        for data in (complete, independent):
            result = evaluate(rule(), terminate(data, SHARED_PARTY, at(2)))
            self.assertEqual(result['rows'][0]['whole_requirement'], 'gap')

    def test_fresh_evidence_after_expiry(self):
        later = repair(baseline(12), '2027-01-02T12:00:00Z')
        self.assertTrue(evaluate(rule(), later)['full_coverage_supported'])

    def test_invalid_inputs(self):
        for index in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                baseline(index)
        for when in (at(1), '2026-12-02T12:00:00'):
            with self.assertRaises(ValueError):
                repair(baseline(1), when)
