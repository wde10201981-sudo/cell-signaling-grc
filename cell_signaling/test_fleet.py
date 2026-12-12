"""Acceptance checks for integrated rule, evidence, timer and delivery boundaries."""
from contextlib import closing
import tempfile
from pathlib import Path
import unittest

from cell_signaling import fleet_signals as bus
from cell_signaling.fleet import Fleet, ORG
from cell_signaling.fleet_dashboard import snapshot
from cell_signaling.fleet_data import repair, SHARED_PARTY
from cell_signaling.fleet_demo import exercise
from cell_signaling.loop_example import at, rule
from cell_signaling.qualified_assignment import definition_fingerprint

ASSET = 'ASSET-000000'


def revised():
    policy = rule()
    criterion = policy['eligibility']
    criterion.update(version='draft-0.2', description='Requires documented business delegation')
    criterion['definition_fingerprint'] = definition_fingerprint(policy)
    return criterion


class PopulationChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'test.db'
        self.f = Fleet(self.path)
        self.addCleanup(self.f.close)

    def test_definition_invalidates_prior_support_and_survives_restart(self):
        self.f.seed(3)
        with closing(Fleet(self.path)) as second:
            self.assertEqual(self.f.revise_definition(revised(), 1, at(2), 'Governance', 'Reviewed'),
                             {'not_established': 3})
            second.report(ASSET, at(3), 'Operations', 'Reconciled')
            packet = repair(second.packet(ASSET), at(4))
            record = packet['eligibility_evidence'][0]
            record.update(criterion_version=revised()['version'],
                          definition_fingerprint=revised()['definition_fingerprint'])
            second.observe(packet, 'Assurance')
        with closing(Fleet(self.path)) as fresh:
            self.assertEqual(fresh.approve(ASSET, at(5), 'Governance', 'Reviewed')['kind'], 'closed')
            self.assertEqual(fresh.summary()['status'], {'closed': 1, 'open': 2})
            self.assertEqual(fresh.history(ASSET)[0]['assessment']['input_snapshot']['rule'], rule())

    def test_reject_wrong_role_fingerprint_revision_and_rollback(self):
        self.f.seed(2)
        for actor, definition in [('Operations', revised()), ('Governance', dict(revised(), description='x'))]:
            with self.assertRaises(ValueError):
                self.f.revise_definition(definition, 1, at(2), actor, 'Change')
        with self.assertRaises(ValueError):
            self.f.revise_definition(revised(), 1, at(1), 'Governance', 'Backdated')
        self.assertEqual(self.f.db.execute('SELECT COUNT(*) FROM fleet_rules').fetchone()[0], 0)
        self.assertEqual(self.f.summary()['status'], {'monitoring': 2})
        self.f.revise_definition(revised(), 1, at(2), 'Governance', 'Reviewed')
        with self.assertRaises(ValueError):
            self.f.revise_definition(revised(), 1, at(3), 'Governance', 'Replay')

    def test_withdrawal_after_verification_blocks_approval(self):
        self.f.seed(1)
        p = self.f.packet(ASSET)
        p['evaluation_time'] = at(2)
        p['assignments'][0]['withdrawn'] = True
        self.f.observe(p, 'Assurance')
        self.f.report(ASSET, at(3), 'Operations', 'Updated')
        self.f.observe(repair(p, at(4)), 'Assurance')
        latest = self.f.packet(ASSET)
        latest['evaluation_time'] = at(5)
        latest['eligibility_evidence'][0]['withdrawn'] = True
        self.assertEqual(self.f.observe(latest, 'Assurance')['kind'], 'failed')
        with self.assertRaises(ValueError):
            self.f.approve(ASSET, at(6), 'Governance', 'Old result')

    def test_bounded_monitor_handles_simultaneous_expiry(self):
        self.f.seed(5)
        for remaining in (3, 1, 0):
            self.f.tick('2027-01-01T00:00:00Z', limit=2)
            self.assertEqual(self.f.summary()['status'].get('monitoring', 0), remaining)

    def test_monitor_cannot_renew_departure_evidence(self):
        self.f.seed(13)
        self.f.terminate(SHARED_PARTY, 1, at(2))
        self.f.tick('2027-01-01T00:00:00Z')
        old = self.f.packet('ASSET-000012')['eligibility_evidence'][0]
        self.assertEqual(old['received_at'], at(2))

    def test_recovery_metrics_include_closed_cycles(self):
        self.f.seed(47)
        exercise(self.f)
        self.assertEqual(snapshot(self.path)['cycles'], [35, 35, 0, 240, 24])

    def test_full_demo(self):
        self.f.seed(100)
        result = exercise(self.f)
        self.assertEqual(result['recovered'], 35)
        self.assertEqual(result['final']['signals']['delivered'], 248)
        self.assertEqual(result['final']['status'], {'monitoring': 100})
        self.assertEqual(result['final']['outcome'], {'supported': 100})

    def test_quarantined_ancestor_blocks_then_recovers(self):
        self.f.seed(13)
        self.f.terminate(SHARED_PARTY, 1, at(2))
        for day in (3, 4, 5):
            self.f.tick(at(day), unavailable=['CELL-003'])
        asset = 'ASSET-000012'
        with self.assertRaises(ValueError):
            self.f.report(asset, at(6), 'Operations', 'Not delivered')
        root = self.f.db.execute("SELECT signal_id FROM fleet_outbox WHERE kind='termination'").fetchone()[0]
        with self.f.db:
            bus.replay(self.f.db, root)
        self.f.tick(at(7))
        self.f.report(asset, at(8), 'Operations', 'Delivered')


class RoutePermissions(unittest.TestCase):
    """Exercise every declared cell against the independently specified role matrix."""
    def check_route(self, kind, cell, endpoint, allowed):
        with closing(Fleet(':memory:')) as fleet:
            def send():
                return bus.emit(fleet.db, kind, ORG, ASSET, 1, at(1), {}, **{endpoint: cell})
            if allowed:
                self.assertTrue(send())
            else:
                with self.assertRaises(ValueError):
                    send()
                self.assertEqual(sum(bus.stats(fleet.db).values()), 0)


def _permission_test(kind, cell, endpoint, allowed):
    def run(self):
        self.check_route(kind, cell, endpoint, allowed)
    return run


for event, pair in dict(termination=(3, 2), reassess=(2, 5), assigned=(5, 4), risk=(5, 6),
                        report=(4, 5), verified=(5, 1), closed=(1, 4), escalate=(5, 6),
                        changed=(1, 5)).items():
    for endpoint, expected in zip(('source', 'destination'), pair):
        for index in range(1, 7):
            setattr(RoutePermissions, f'test_{event}_{endpoint}_{index}',
                    _permission_test(event, f'CELL-{index:03d}', endpoint, index == expected))
