"""Read-only regression tests for hash and CSV parse failure reporting."""
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cell_signaling import intake_demo
from cell_signaling.intake import INVENTORY, load_inputs, assess

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'examples/intake_v2_unseen'


class IntakeIntegrityFailureTests(unittest.TestCase):
    def setUp(self):
        self.exports, self.decisions, self.rule = load_inputs(FIXTURE)

    def make_parse_only_failure(self):
        """Corrupt a temporary input while rebinding only its disposable D5 hash."""
        self.exports[INVENTORY] += b' '
        d5 = next(d for d in self.decisions['decisions'] if d['id'] == 'D5')
        d5['file_sha256'][INVENTORY] = hashlib.sha256(self.exports[INVENTORY]).hexdigest()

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

    def test_parse_only_failure_returns_input_invalid_and_no_assessment(self):
        self.make_parse_only_failure()
        result = assess(self.exports, self.decisions, self.rule)

        self.assertEqual(result['processing_status'], 'input_invalid')
        self.assertEqual(result['hash_mismatches'], [])
        self.assertFalse(result['assessment_usable'])
        self.assertEqual(result['parse_error']['type'], 'ValueError')
        self.assertIn('Malformed CSV row: ' + INVENTORY, result['parse_error']['message'])
        self.assertIsNone(result['evaluator_result'])
        self.assertIsNone(result['packet'])
        self.assertEqual(result['assets'], [])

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

    def test_direct_main_parse_only_failure_exits_one_without_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'fixture'
            shutil.copytree(FIXTURE, root)
            inventory = root / INVENTORY
            data = inventory.read_bytes() + b' '
            inventory.write_bytes(data)
            decisions_path = root / 'reviewer/decisions.json'
            document = json.loads(decisions_path.read_text(encoding='utf-8'))
            d5 = next(d for d in document['decisions'] if d['id'] == 'D5')
            d5['file_sha256'][INVENTORY] = hashlib.sha256(data).hexdigest()
            decisions_path.write_text(json.dumps(document), encoding='utf-8')
            stderr = io.StringIO()
            with patch('sys.argv', ['intake_demo', '--root', str(root)]), contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as raised:
                    intake_demo.main()

        self.assertEqual(raised.exception.code, 1)
        self.assertIn('Intake failed; no assessment result is usable: Malformed CSV row: ' + INVENTORY, stderr.getvalue())
        self.assertNotIn('SYNTHETIC INTAKE', stderr.getvalue())

    def test_unseen_verifier_covers_all_frozen_assets_and_variants(self):
        script = ROOT / 'examples/intake_v2_unseen/verify_unseen.py'
        run = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True)

        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result['key_sha256'], 'f97a27386e046e3a90c63f2b1ad8e6bc56e2c6b75fc65dc6df5d3c15ffe17541')
        self.assertTrue(result['passed'])
        self.assertEqual(len(result['assets']), 15)
        self.assertTrue(all(asset['match'] for asset in result['assets']))
        self.assertEqual(
            {variant['id'] for variant in result['variants']},
            {'changed_export_byte', 'crlf_exports', 'missing_assignment_timestamp',
             'remove_note', 'remove_scoped_confirmation'},
        )
        self.assertTrue(all(variant['match'] for variant in result['variants']))

        changed = next(v for v in result['variants'] if v['id'] == 'changed_export_byte')
        self.assertEqual(changed['processing_status'], 'review_hash_mismatch')
        self.assertEqual(changed['parse_error']['stage'], 'csv_parse_or_contract')
        self.assertFalse(changed['evaluator_result_present'])
        self.assertEqual(changed['asset_result_count'], 0)
        self.assertEqual(changed['cli_exit'], 2)
        self.assertTrue(any(d['file'] == INVENTORY for d in changed['diagnostics']))

        timestamp = next(v for v in result['variants'] if v['id'] == 'missing_assignment_timestamp')
        self.assertEqual(timestamp['exception'], 'ContractError')
        self.assertTrue(timestamp['match'], 'ContractError is a ValueError subclass')


if __name__ == '__main__':
    unittest.main()
