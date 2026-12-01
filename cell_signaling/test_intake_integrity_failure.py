"""Read-only regression tests for hash and CSV parse failure reporting."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cell_signaling.intake import INVENTORY, load_inputs, assess

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'examples/intake_v2_unseen'


class IntakeIntegrityFailureTests(unittest.TestCase):
    def setUp(self):
        self.exports, self.decisions, self.rule = load_inputs(FIXTURE)

    def test_hash_mismatch_and_malformed_csv_return_both_diagnostics(self):
        self.exports[INVENTORY] += b' '
        result = assess(self.exports, self.decisions, self.rule)

        self.assertFalse(result['assessment_usable'])
        self.assertEqual(result['processing_status'], 'review_hash_mismatch')
        self.assertIsNone(result['evaluator_result'])
        self.assertEqual(result['assets'], [])
        self.assertEqual(result['parse_error']['stage'], 'csv_parse_or_contract')
        self.assertEqual(result['parse_error']['type'], 'ValueError')
        self.assertIn('Malformed CSV row: ' + INVENTORY, result['parse_error']['message'])
        mismatch = next(item for item in result['hash_mismatches'] if item['file'] == INVENTORY)
        self.assertNotEqual(mismatch['expected_sha256'], mismatch['actual_sha256'])
        self.assertFalse(result['file_review'][INVENTORY])

    def test_cli_reports_hash_and_parse_errors_and_exits_two_without_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'fixture'
            shutil.copytree(FIXTURE, root)
            inventory = root / INVENTORY
            inventory.write_bytes(inventory.read_bytes() + b' ')
            run = subprocess.run(
                [sys.executable, '-m', 'cell_signaling.intake_demo', '--root', str(root)],
                cwd=ROOT, capture_output=True, text=True,
            )

        self.assertEqual(run.returncode, 2)
        self.assertIn('D5 review hash mismatch for ' + INVENTORY, run.stderr)
        self.assertIn('CSV/input failure (ValueError): Malformed CSV row: ' + INVENTORY, run.stderr)
        self.assertIn('Assessment unusable', run.stderr)
        self.assertEqual(run.stdout, '')
        self.assertNotIn('actual=', run.stdout)

    def test_cli_json_includes_both_diagnostics_for_unusable_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'fixture'
            shutil.copytree(FIXTURE, root)
            inventory = root / INVENTORY
            inventory.write_bytes(inventory.read_bytes() + b' ')
            run = subprocess.run(
                [sys.executable, '-m', 'cell_signaling.intake_demo', '--root', str(root), '--json'],
                cwd=ROOT, capture_output=True, text=True,
            )

        self.assertEqual(run.returncode, 2)
        self.assertIn('D5 review hash mismatch for ' + INVENTORY, run.stderr)
        self.assertIn('"assessment_usable": false', run.stdout)
        self.assertIn('"parse_error"', run.stdout)
        self.assertIn('"hash_mismatches"', run.stdout)
        self.assertNotIn('expected=', run.stdout)


if __name__ == '__main__':
    unittest.main()
