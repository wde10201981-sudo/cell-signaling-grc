"""Whole-fleet acceptance and fault injection across cell boundaries."""
from collections import Counter
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cell_signaling.fleet import Fleet
from cell_signaling.fleet_data import repair
from cell_signaling.loop_example import at, rule
from cell_signaling.qualified_assignment import evaluate


LOSS = 'EMP-00124'
ASSET = 'ASSET-000012'
NEIGHBOR = 'ASSET-000013'


class FleetBoundaries(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'fleet.sqlite'
        self.f = Fleet(self.path)
        self.addCleanup(lambda: self.f.close())

    def restart(self):
        self.f.close()
        self.f = Fleet(self.path)

    def pending(self):
        self.f.seed(14)
        self.f.terminate(LOSS, 1, at(2))
        self.f.report(ASSET, at(3), 'Operations', 'Updated register')

    def status(self, asset=ASSET):
        return self.f.history(asset)[-1]['state']['status']

    def snapshot(self):
        # A rejected action must leave no partial projection or delivery intent.
        return tuple([tuple(row) for row in self.f.db.execute(
            f'SELECT * FROM {table} ORDER BY {key}')]
            for table, key in [('assets', 'key'), ('fleet_outbox', 'signal_id')])

    def reject(self, call, *args):
        before = self.snapshot()
        with self.assertRaises(ValueError):
            call(*args)
        self.assertEqual(self.snapshot(), before)

    def test_47_impacts_exact_population_and_replay_after_restart(self):
        self.f.seed(50)
        untouched = self.f.history('ASSET-000047')
        actual = self.f.terminate(LOSS, 2, at(2))
        self.assertEqual(actual, Counter(supported=12, gap=25, not_established=7, needs_review=3))
        for i, expected in enumerate(['supported'] * 12 + ['gap'] * 25 +
                                     ['not_established'] * 7 + ['needs_review'] * 3):
            subject = f'ASSET-{i:06d}'
            with self.subTest(asset=subject):
                event = self.f.history(subject)[-1]
                self.assertEqual(event['outcome'], expected)
                self.assertEqual(event['state']['status'],
                                 'monitoring' if expected == 'supported' else 'open')
        self.assertEqual(self.f.history('ASSET-000047'), untouched)
        self.restart()
        before = self.snapshot()
        self.assertEqual(self.f.terminate(LOSS, 2, at(2)), Counter())
        self.assertEqual(before, self.snapshot())
        self.reject(self.f.terminate, LOSS, 1, at(3))
        self.reject(self.f.terminate, LOSS, 2, at(3))

    def test_abort_mid_batch_reverts_claim_projection_and_messages(self):
        self.f.seed(14)
        before = self.snapshot()
        histories = [self.f.history(s) for s in (ASSET, NEIGHBOR)]
        for op in ('UPDATE', 'INSERT'):
            self.f.db.execute(f"""
                CREATE TEMP TRIGGER fail_{op} BEFORE {op} ON assets
                WHEN NEW.subject = '{NEIGHBOR}'
                BEGIN SELECT RAISE(ABORT, 'injected interruption'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'injected interruption'):
            self.f.terminate(LOSS, 1, at(2))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([self.f.history(s) for s in (ASSET, NEIGHBOR)], histories)
        self.restart()
        self.assertEqual(self.f.terminate(LOSS, 1, at(2)), Counter(supported=12, gap=2))

    def test_distinct_authority_survives_restart_and_neighbor_stays_open(self):
        self.pending()
        other = self.f.history(NEIGHBOR)
        self.reject(self.f.approve, ASSET, at(4), 'Governance', 'Trust Operations')
        self.reject(self.f.report, NEIGHBOR, at(3), 'Assurance', 'Impersonation')
        fresh = repair(self.f.packet(ASSET), at(4))
        self.reject(self.f.observe, fresh, 'Operations')
        self.f.observe(fresh, 'Assurance')
        self.restart()
        self.assertEqual(self.status(), 'verified')
        for actor in ('Operations', 'Assurance', 'Unknown'):
            self.reject(self.f.approve, ASSET, at(5), actor, 'Self-approval')
        self.f.approve(ASSET, at(5), 'Governance', 'Checked replacement evidence')
        self.assertEqual(self.status(), 'closed')
        self.assertEqual(self.f.history(NEIGHBOR), other)
        self.reject(self.f.approve, ASSET, at(6), 'Governance', 'Duplicate')

    def test_equivalent_supported_packet_wrong_scope(self):
        self.pending()
        for key in ('organization', 'namespace', 'subject_type'):
            with self.subTest(key=key):
                proposal = repair(self.f.packet(ASSET), at(4))
                if key == 'organization':
                    proposal[key] = 'other'
                else:
                    proposal['subjects'][0][key] = 'other'
                if key == 'namespace':
                    proposal['inventory']['reconciled_namespaces'] = ['other']
                    proposal['expected_namespaces'] = ['other']
                for item in proposal['assignments'] + proposal['eligibility_evidence']:
                    item[key] = 'other'
                self.assertTrue(evaluate(rule(), proposal)['full_coverage_supported'])
                self.reject(self.f.observe, proposal, 'Assurance')
        self.assertEqual(self.status(), 'pending')

    def test_backdated_repair_rejected_even_with_new_ids(self):
        self.pending()
        proposal = repair(self.f.packet(ASSET), at(4))
        proposal['eligibility_evidence'][0]['valid_from'] = at(3)
        self.assertTrue(evaluate(rule(), proposal)['full_coverage_supported'])
        self.reject(self.f.observe, proposal, 'Assurance')

    def test_expiration_blocks_approval_and_requires_new_evidence(self):
        self.pending()
        proposal = repair(self.f.packet(ASSET), at(4))
        proposal['eligibility_evidence'][0]['valid_until'] = at(5)
        self.f.observe(proposal, 'Assurance')
        self.reject(self.f.approve, ASSET, at(5), 'Governance', 'Expired')
        self.f.observe(repair(proposal, at(6)), 'Assurance')
        self.f.approve(ASSET, at(7), 'Governance', 'Checked refreshed evidence')
        self.assertEqual(self.status(), 'closed')

    def test_overdue_escalation_once_across_restart(self):
        self.pending()
        self.f.tick(at(10))
        overdue = self.f.history(NEIGHBOR)
        self.assertTrue(overdue[-1]['state']['escalated'])
        self.assertFalse(self.f.history(ASSET)[-1]['state']['escalated'])
        self.restart()
        self.f.tick(at(11))
        self.assertEqual(self.f.history(NEIGHBOR), overdue)

    def test_repaired_asset_loses_new_owner_in_second_cycle(self):
        self.pending()
        fresh = repair(self.f.packet(ASSET), at(4))
        self.f.observe(fresh, 'Assurance')
        self.f.approve(ASSET, at(5), 'Governance', 'Confirmed replacement')
        other = self.f.history(NEIGHBOR)
        replacement = fresh['assignments'][0]['party_ids'][0]
        self.assertEqual(self.f.terminate(replacement, 1, at(6)), Counter(gap=1))
        self.assertEqual(self.status(), 'open')
        self.assertEqual(self.f.history(ASSET)[-1]['state']['cycle'], 2)
        self.assertEqual(self.f.history(NEIGHBOR), other)

    def test_expiration_on_clock_tick_without_owner_change(self):
        self.f.seed(2)
        self.f.tick('2026-12-31T23:59:59Z')
        self.assertEqual(self.status('ASSET-000000'), 'monitoring')
        self.f.tick('2027-01-01T00:00:00Z')
        for asset in ('ASSET-000000', 'ASSET-000001'):
            self.assertEqual(self.status(asset), 'open')
            self.assertEqual(self.f.history(asset)[-1]['outcome'], 'not_established')

    def test_unknown_and_multi_subject_repair_cannot_register_asset(self):
        self.pending()
        packet = repair(self.f.packet(ASSET), at(4))
        packet['subjects'].extend(self.f.packet(NEIGHBOR)['subjects'])
        self.reject(self.f.observe, packet, 'Assurance')
        packet['subjects'] = packet['subjects'][:1]
        for row in packet['subjects'] + packet['assignments'] + packet['eligibility_evidence']:
            row['subject_id'] = 'NEW-ASSET'
        self.reject(self.f.observe, packet, 'Assurance')

    def test_replay_older_snapshot_after_fresh_verification(self):
        self.pending()
        packet = repair(self.f.packet(ASSET), at(4))
        self.f.observe(packet, 'Assurance')
        self.reject(self.f.observe, packet, 'Assurance')
        packet['evaluation_time'] = at(5)
        self.reject(self.f.observe, packet, 'Assurance')
        self.assertEqual(self.status(), 'verified')

    def test_recovery_trace_all_six_cells_participate(self):
        self.pending()
        self.f.observe(repair(self.f.packet(ASSET), at(4)), 'Assurance')
        self.f.approve(ASSET, at(5), 'Governance', 'Checked fresh proof')
        rows = self.f.db.execute(
            'SELECT source,destination,kind,correlation FROM fleet_outbox WHERE subject IN (?,?)',
            (ASSET, LOSS)).fetchall()
        cells = {cell for row in rows for cell in row[:2]}
        self.assertEqual(cells, {f'CELL-{i:03d}' for i in range(1, 7)})
        self.assertTrue({'termination', 'reassess', 'assigned', 'risk', 'report', 'verified',
                         'closed'} <= {row['kind'] for row in rows})
        self.assertEqual(len({row['correlation'] for row in rows}), 1)

    def test_departure_cannot_be_undone_by_newly_dated_baseline(self):
        self.f.seed(14)
        p = self.f.packet(ASSET)
        self.f.terminate(LOSS, 1, at(2))
        self.f.report(ASSET, at(3), 'Operations', 'Claims prior owner returned')
        p['evaluation_time'] = at(4)
        for row in p['assignments'] + p['eligibility_evidence']:
            row.update(id=row['id'] + '/revised', received_at=at(4), valid_from=at(4))
        self.assertTrue(evaluate(rule(), p)['full_coverage_supported'])
        self.reject(self.f.observe, p, 'Assurance')

    def test_declared_coowners_each_must_be_considered(self):
        self.f.seed(14)
        self.f.terminate(LOSS, 1, at(2))
        self.assertEqual(self.status('ASSET-000000'), 'monitoring')
        self.assertEqual(self.f.terminate('DEPUTY-ASSET-000000', 1, at(3)), Counter(gap=1))
        self.assertEqual(self.status('ASSET-000000'), 'open')
        self.assertEqual(self.status('ASSET-000001'), 'monitoring')

    def test_departure_before_future_assignment_does_not_block_due_batch(self):
        self.f.seed(2)
        # An appointment scheduled for day four is not yet a current graph edge.
        p = self.f.packet('ASSET-000000')
        p['evaluation_time'] = at(2)
        p['assignments'][0]['valid_from'] = at(4)
        self.f.observe(p, 'Assurance')
        other = self.f.packet('ASSET-000001')
        other['evaluation_time'] = at(2)
        other['assignments'][0]['valid_until'] = at(4)
        self.f.observe(other, 'Assurance')
        self.f.terminate('DEPUTY-ASSET-000000', 1, at(3))
        self.f.tick(at(5))
        last = self.f.history('ASSET-000000')[-1]
        parties = last['assessment']['rows'][0]['party_results']
        outcomes = {row['party_id']: row['outcome'] for row in parties}
        self.assertEqual(outcomes['DEPUTY-ASSET-000000'], 'gap')
        self.assertEqual(outcomes[LOSS], 'supported')
        self.assertEqual(self.status('ASSET-000001'), 'open')

    def test_offline_owner_must_receive_assignment_before_reporting(self):
        self.f.seed(13)
        self.f.terminate(LOSS, 1, at(2))
        self.f.tick(at(3), unavailable=('CELL-004',))
        self.restart()
        self.reject(self.f.report, ASSET, at(4), 'Operations', 'No receipt')
        self.f.tick(at(5))
        self.reject(self.f.report, ASSET, at(4), 'Operations', 'Earlier than receipt')
        self.f.report(ASSET, at(6), 'Operations', 'Reconciled register')
        self.assertEqual(self.status(), 'pending')

    def test_prerequisite_cannot_implicitly_retry_failed_ancestor(self):
        self.f.seed(13)
        self.f.terminate(LOSS, 1, at(2))
        # An unavailable Assurance cell blocks the parent reassessment message.
        # Its untouched assignment must wait for an explicit monitor retry.
        self.f.tick(at(3), unavailable=('CELL-005',))
        self.reject(self.f.report, ASSET, at(4), 'Operations', 'Still blocked')
        self.f.tick(at(5))
        self.f.report(ASSET, at(6), 'Operations', 'Updated register')
        self.assertEqual(self.status(), 'pending')
