"""Exact-byte review and checkout regression tests; no model calls."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from cell_signaling.intake import load_inputs, assess, INVENTORY

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'examples/intake_v1'

class IntakeBytesTests(unittest.TestCase):
    def test_crlf_withdraws_review_and_reports_exact_hashes(self):
        exports, decisions, rule = load_inputs(FIXTURE)
        exports[INVENTORY] = exports[INVENTORY].replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        result = assess(exports, decisions, rule)
        self.assertFalse(result['file_review'][INVENTORY])
        self.assertFalse(result['assessment_usable'])
        self.assertEqual(result['processing_status'], 'review_hash_mismatch')
        diagnostic = next(x for x in result['hash_mismatches'] if x['file'] == INVENTORY)
        import hashlib
        expected = next(d for d in decisions['decisions'] if d['id'] == 'D5')['file_sha256'][INVENTORY]
        self.assertEqual(diagnostic['expected_sha256'], expected)
        self.assertEqual(diagnostic['actual_sha256'], hashlib.sha256(exports[INVENTORY]).hexdigest())
        for text in (INVENTORY, expected, diagnostic['actual_sha256'], 'line-ending conversion', 'Review withdrawn'):
            self.assertIn(text, diagnostic['message'])

    def test_cli_does_not_print_coverage_table_after_hash_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'fixture'; shutil.copytree(FIXTURE, root)
            f = root / INVENTORY
            f.write_bytes(f.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
            run = subprocess.run([sys.executable, '-m', 'cell_signaling.intake_demo', '--root', str(root)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn('expected ', run.stderr); self.assertIn('actual ', run.stderr)
            self.assertIn('line-ending conversion', run.stderr)
            self.assertNotIn('actual=not_established', run.stdout)

    def test_attributes_cover_exports_and_preserve_checkout_bytes(self):
        # Real Git index and checkout, with the Windows-style conversion setting.
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            def git(*args):
                return subprocess.run(['git', '-C', str(p), *args], check=True, capture_output=True).stdout
            git('init'); git('config', 'core.autocrlf', 'true')
            shutil.copyfile(ROOT / '.gitattributes', p / '.gitattributes')
            files = list((FIXTURE / 'exports').iterdir())
            expected = {}
            for f in files:
                rel = 'examples/intake_v1/exports/' + f.name
                target = p / rel; target.parent.mkdir(parents=True, exist_ok=True)
                expected[rel] = f.read_bytes(); target.write_bytes(expected[rel])
            git('add', '.gitattributes', 'examples/intake_v1/exports')
            for rel, data in expected.items():
                self.assertIn(b'text: unset', git('check-attr', 'text', '--', rel))
                self.assertEqual(git('show', ':' + rel), data)
                (p / rel).unlink()  # Disposable test files only.
            git('checkout-index', '-a')
            for rel, data in expected.items(): self.assertEqual((p / rel).read_bytes(), data)

if __name__ == '__main__':
    unittest.main()
