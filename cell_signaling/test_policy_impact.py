from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cell_signaling.impact_demo import demo
from cell_signaling.policy_impact import Impact
from cell_signaling.portfolio import Portfolio
from cell_signaling.requirement_demo import sample
from cell_signaling.requirements import Requirement


class PolicyImpactTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'impact.sqlite'
        self.p = Portfolio(self.path)
        self.addCleanup(self.p.close)
        self.report = demo(self.p)
        self.g = Impact(self.p)
        self.a, _ = sample()
        self.b, self.doc = sample(3, self.a)

    def test_isolation_and_replay(self):
        r = self.report
        self.assertEqual(r['assets'], 2)
        self.assertEqual({c['workflow'] for c in r['candidates']},
                         {self.a.workflow_key(x) for x in 'AB'})
        self.assertEqual({c['prior_outcome'] for c in r['candidates']}, {'supported'})
        self.assertEqual(r['counts'], dict(standard=1, procedure=1, control=1, execution=1,
                                          evidence=1, risk=1, action=1))
        self.assertEqual(self.g.revision(self.a, self.b), r)
        self.assertEqual(self.p.summary()['status'], {'monitoring': 3})
        self.assertEqual(self.p.db.execute('SELECT count(*) FROM policy_events').fetchone()[0], 3)

    def test_shared_control(self):
        self.g.link('DEMO', ('requirement','OTHER-REVIEW'), ('control','CTRL-001'))
        result = self.g.trace('DEMO', ('control','CTRL-001'))
        self.assertEqual(len(result['candidates']), 3)
        self.assertEqual(len(self.g.revision(self.a, self.b)['candidates']), 2)

    def test_cycle_and_shared_paths(self):
        self.g.link('DEMO', ('standard','STD'), ('standard','ALT'))
        self.g.link('DEMO', ('standard','ALT'), ('standard','STD'))
        self.g.link('DEMO', ('standard','ALT'), ('procedure','PROC'))
        r = self.g.trace('DEMO', ('regulation','REG'))
        self.assertEqual(r['counts']['standard'], 2)
        self.assertEqual(r['counts']['procedure'], 1)
        self.assertEqual(r['assets'], 2)
        self.assertEqual(self.g.trace('OTHER', ('regulation','REG'))['records'], [])

    def test_saved_snapshot(self):
        self.g.link('DEMO', ('control','CTRL-001'), ('risk','ADDITIONAL'))
        self.assertEqual(self.g.revision(self.a,self.b)['counts']['risk'], 2)
        with closing(Portfolio(self.path)) as other:
            self.assertEqual(Impact(other).saved(self.report['report_id']), self.report)

    def test_reject_wrong_revision_or_partial_report(self):
        with self.assertRaises(ValueError):
            self.g.revision(self.a, self.b, limit=2)
        third, _ = sample(12, self.b)
        with self.assertRaises(ValueError):
            self.g.revision(self.b, third)
        with self.assertRaises(ValueError):
            self.g.revision(self.a, third)
        self.assertEqual(self.p.db.execute('SELECT count(*) FROM impact_reports').fetchone()[0], 1)

    def test_control_replacement(self):
        new = Requirement(dict(self.b.body, controls=['NEW']), self.doc)
        result = self.g.revision(self.a, new)
        self.assertEqual({r['id'] for r in result['records'] if r['type']=='control'},
                         {'CTRL-001','NEW'})

    def test_invalid_link_and_corruption(self):
        with self.assertRaises(ValueError):
            self.g.link('DEMO', ('action','A'), ('policy','P'))
        with self.p.db:
            self.p.db.execute("UPDATE impact_reports SET body='{}'")
        with self.assertRaises(ValueError):
            self.g.saved(self.report['report_id'])
