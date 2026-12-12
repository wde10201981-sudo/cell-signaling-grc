"""Relationship isolation, event ordering and bounded impact discovery."""
import sqlite3
import unittest

from cell_signaling.fleet_graph import affected, claim, explain, index_packet, init, link
from cell_signaling.loop_example import at, packet, rule


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        init(self.db)

    def test_sorted_multi_owner_and_duplicates(self):
        p = packet(1)
        p['assignments'][0]['party_ids'] += ['EMP-2']
        p['assignments'].append(dict(p['assignments'][0], id='second'))
        for key in ('z', 'a', 'z'):
            index_packet(self.db, key, p, rule())
        for owner in ('EMP-1', 'EMP-2'):
            self.assertEqual(affected(self.db, 'DEMO', owner), ['a', 'z'])
            self.assertEqual(affected(self.db, 'another', owner), [])

    def test_reindex_removes_old_ownership_only(self):
        index_packet(self.db, 'a', packet(1), rule())
        link(self.db, 'DEMO', 'depends_on', 'a', 'b')
        index_packet(self.db, 'a', packet(2, 'gap'), rule())
        self.assertEqual(affected(self.db, 'DEMO', 'EMP-1'), [])
        self.assertEqual(explain(self.db, 'DEMO', 'asset', 'b')[0]['id'], 'a')

    def test_no_assignment_candidates(self):
        for fields in (dict(withdrawn=True), dict(reviewed=False), dict(received_at=at(3)),
                       dict(valid_from=at(3)), dict(valid_until=at(2)), dict(subject_type='other'),
                       dict(namespace='other'), dict(subject_id='other'), dict(responsibility='other'),
                       dict(party_ids=[])):
            with self.subTest(fields=fields):
                p = packet(2)
                p['assignments'][0].update(fields)
                index_packet(self.db, 'a', p, rule())
                self.assertEqual(affected(self.db, 'DEMO', 'EMP-1'), [])

    def test_cross_org_input_rejected(self):
        p = packet(1)
        p['assignments'][0]['organization'] = 'other'
        with self.assertRaises(ValueError):
            index_packet(self.db, 'a', p, rule())

    def test_cycle_convergence_and_direct_owners(self):
        index_packet(self.db, 'a', packet(1), rule())
        for src, dst in [('b', 'a'), ('c', 'a'), ('c', 'b'), ('a', 'c')]:
            link(self.db, 'DEMO', 'depends_on', src, dst)
        link(self.db, 'another', 'depends_on', 'd', 'a')
        self.assertEqual(affected(self.db, 'DEMO', 'EMP-1'), ['a'])
        changes = explain(self.db, 'DEMO', 'party', 'EMP-1')
        self.assertEqual([(c['type'], c['id'], len(c['path'])) for c in changes],
                         [('asset', 'a', 1), ('assessment', 'a', 2),
                          ('asset', 'b', 2), ('asset', 'c', 2)])

    def test_control_evidence_path(self):
        index_packet(self.db, 'a', packet(1), rule())
        link(self.db, 'DEMO', 'implemented_by', rule()['id'], 'C')
        link(self.db, 'DEMO', 'supported_by', 'C', 'E')
        paths = explain(self.db, 'DEMO', 'evidence', 'E')
        self.assertEqual([step['relation'] for step in paths[-1]['path']],
                         ['supported_by', 'implemented_by', 'subject_to', 'assesses'])

    def test_bounds_and_unknown_relations(self):
        index_packet(self.db, 'a', packet(1), rule())
        self.assertEqual(len(explain(self.db, 'DEMO', 'party', 'EMP-1', max_depth=1)), 1)
        with self.assertRaises(ValueError):
            explain(self.db, 'DEMO', 'party', 'EMP-1', limit=1)
        with self.assertRaises(ValueError):
            link(self.db, 'DEMO', 'unknown', 'a', 'b')
        with self.assertRaises(ValueError):
            explain(self.db, 'DEMO', 'unknown', 'a')

    def test_revision_replay_conflict_and_org_scope(self):
        self.assertTrue(claim(self.db, 'a', 'party', 2, {'x': 1, 'y': 2}))
        self.assertFalse(claim(self.db, 'a', 'party', 2, {'y': 2, 'x': 1}))
        with self.assertRaises(ValueError):
            claim(self.db, 'a', 'party', 2, {'x': 3})
        for bad in (1, 0, -1, False, 2.5, '3', 2**63):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                claim(self.db, 'a', 'party', bad, {})
        self.assertTrue(claim(self.db, 'b', 'party', 1, {}))
        self.assertTrue(claim(self.db, 'a', 'other', 1, {}))
        self.assertTrue(claim(self.db, 'a', 'party', 3, {}))

    def test_atomic_rollback(self):
        with self.assertRaises(RuntimeError), self.db:
            claim(self.db, 'a', 'party', 1, {})
            index_packet(self.db, 'a', packet(1), rule())
            init(self.db)
            raise RuntimeError('simulated failure')
        self.assertTrue(claim(self.db, 'a', 'party', 1, {}))
        self.assertEqual(affected(self.db, 'DEMO', 'EMP-1'), [])
