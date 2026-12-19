import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from cell_signaling import fleet_dashboard as report, fleet_signals, fleet_store


class DashboardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        # Exercise URI escaping with characters permitted in Windows filenames.
        self.db = Path(folder.name) / 'fleet #1%20.sqlite'
        self.html = self.db.with_suffix('.html')
        db = fleet_store.connect(self.db)
        fleet_signals.init(db)
        self.addCleanup(db.close)
        self.connection = db

    def test_empty_snapshot_read_only(self):
        original = self.db.read_bytes()
        self.assertEqual(report.snapshot(self.db), dict(assets=[], signals=[], routes=[]))
        self.assertEqual(self.db.read_bytes(), original)

    def test_missing_db_does_not_create_files(self):
        missing = self.db.parent / 'absent'
        with self.assertRaises(sqlite3.Error):
            report.write(missing, self.html)
        self.assertFalse(missing.exists())
        self.assertFalse(self.html.exists())

    def test_export_protects_existing_report(self):
        self.html.write_text('saved', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            report.write(self.db, self.html)
        self.assertEqual(self.html.read_text(encoding='utf-8'), 'saved')

    def test_no_evidence_payload_or_active_content(self):
        subject = '</script><script>alert(5)</script>'
        with self.connection as db:
            fleet_signals.emit(db, 'risk', 'DEMO', subject, 1, '2026-12-22T00:00:00Z',
                               {'private': 'sensitive details'})
        report.write(self.db, self.html)
        page = self.html.read_text(encoding='utf-8')
        self.assertNotIn(subject, page)
        self.assertNotIn('sensitive details', page)
        raw = page.split('id="data">')[1].split('</script>')[0]
        self.assertEqual(json.loads(raw)['signals'][0][0], subject)

    def test_trace_window_does_not_truncate_totals(self):
        with self.connection as db:
            for i in range(501):
                fleet_signals.emit(db, 'risk', 'DEMO', str(i), 1, '2026-12-22T00:00:00Z', {})
        view = report.snapshot(self.db)
        self.assertEqual(len(view['signals']), 500)
        self.assertEqual(view['routes'], [('CELL-005', 'CELL-006', 'queued', 501)])
