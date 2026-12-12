"""Adversarial checks across the evidence, work and persistence boundaries."""
import unittest

from cell_signaling.homeostasis import OwnershipLoop
from cell_signaling.loop_example import at, packet, rule
from cell_signaling.qualified_assignment import evaluate


class OwnershipBoundaryTests(unittest.TestCase):
    def setUp(self):
        roles = {'owner': 'A', 'reviewer': 'B', 'approver': 'C'}
        self.loop = OwnershipLoop(':memory:', rule(), roles)
        self.addCleanup(self.loop.close)
        self.loop.observe(packet(1), 'B')
        self.loop.observe(packet(2, 'gap'), 'B')

    def rejected(self, action, *args):
        before = self.loop.history()
        with self.assertRaises(ValueError):
            action(*args)
        self.assertEqual(self.loop.history(), before)

    def status(self):
        return self.loop.history()[-1]['state']['status']

    def test_no_self_certification_or_shortcut(self):
        self.rejected(self.loop.report, at(3), 'B', 'I fixed it')
        self.loop.report(at(3), 'A', 'Owner restored')
        self.rejected(self.loop.close_case, at(4), 'C', 'Trust the owner')
        self.rejected(self.loop.observe, packet(4), 'A')
        self.loop.observe(packet(4), 'B')
        for actor in ('A', 'B', 'unassigned'):
            self.rejected(self.loop.close_case, at(5), actor, 'Approved')
        self.loop.close_case(at(5), 'C', 'Evidence reviewed')
        self.rejected(self.loop.close_case, at(6), 'C', 'Duplicate')

    def test_valid_evidence_for_other_scope_cannot_recover_case(self):
        self.loop.report(at(3), 'A', 'Reassigned')
        for key in ('organization', 'subject_type', 'subject_id', 'namespace'):
            with self.subTest(key=key):
                p = packet(4)
                if key == 'organization':
                    p[key] = 'other'
                else:
                    p['subjects'][0][key] = 'other'
                if key == 'namespace':
                    p['expected_namespaces'] = ['other']
                    p['inventory']['reconciled_namespaces'] = ['other']
                for e in p['assignments'] + p['eligibility_evidence']:
                    e[key] = 'other'
                self.assertTrue(evaluate(rule(), p)['full_coverage_supported'])
                self.rejected(self.loop.observe, p, 'B')

    def test_expiration_at_closure_is_exclusive(self):
        self.loop.report(at(3), 'A', 'Fixed')
        p = packet(4)
        for e in p['eligibility_evidence']:
            e['valid_until'] = at(5)
        self.loop.observe(p, 'B')
        self.assertEqual(self.status(), 'verified')
        self.rejected(self.loop.close_case, at(5), 'C', 'Expired')

    def test_verification_revoked_before_approval(self):
        self.loop.report(at(3), 'A', 'Fixed')
        self.loop.observe(packet(4), 'B')
        self.loop.observe(packet(5, 'gap'), 'B')
        self.assertEqual(self.status(), 'open')
        self.rejected(self.loop.close_case, at(6), 'C', 'Based on day four')

    def test_earlier_cycle_evidence_cannot_restore_new_cycle(self):
        self.loop.report(at(3), 'A', 'Fixed')
        self.loop.observe(packet(4), 'B')
        self.loop.close_case(at(5), 'C', 'Approved')
        self.loop.observe(packet(6, 'gap'), 'B')
        self.loop.report(at(7), 'A', 'Fixed again')
        replay = packet(4)
        replay['evaluation_time'] = at(8)
        self.assertTrue(evaluate(rule(), replay)['full_coverage_supported'])
        try:
            self.loop.observe(replay, 'B')
        except ValueError:
            pass  # Rejecting intake or recording a failed check both block closure.
        self.assertIn(self.status(), ('pending', 'open'))
        self.rejected(self.loop.close_case, at(9), 'C', 'Reused old proof')

    def test_future_dated_contradiction_activates_at_approval(self):
        self.loop.report(at(3), 'A', 'Fixed')
        p = packet(4)
        p['assignments'].extend(packet(5, 'gap')['assignments'])
        self.assertTrue(evaluate(rule(), p)['full_coverage_supported'])
        self.loop.observe(p, 'B')
        self.assertEqual(self.status(), 'verified')
        self.rejected(self.loop.close_case, at(5), 'C', 'Conflict now active')

    def test_refresh_expired_verification_without_fictitious_failure(self):
        self.loop.report(at(3), 'A', 'Fixed')
        p = packet(4)
        for e in p['assignments']:
            e['valid_until'] = at(5)
        self.loop.observe(p, 'B')
        self.rejected(self.loop.close_case, at(5), 'C', 'Expired')
        self.loop.observe(packet(6), 'B')
        self.assertEqual(self.status(), 'verified')
        self.loop.close_case(at(7), 'C', 'Fresh evidence reviewed')
        self.assertEqual(self.status(), 'closed')
        self.assertEqual(self.loop.history()[-1]['state']['cycle'], 1)
