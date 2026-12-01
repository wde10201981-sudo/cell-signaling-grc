"""Acceptance and boundary tests for synthetic intake. No AI calls."""
import copy
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from cell_signaling.intake import assess, load_inputs, run_intake, INVENTORY, OWNERS, DIRECTORY, NOTE

ROOT = Path(__file__).resolve().parents[1] / 'examples/intake_v1'

class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.exports, self.decisions, self.rule = load_inputs(ROOT)

    def run_case(self):
        return assess(self.exports, self.decisions, self.rule)

    def outcomes(self, result):
        return {r['asset_id']: r['actual_result'] for r in result['assets']}

    def remove(self, did):
        self.decisions['decisions'] = [d for d in self.decisions['decisions'] if d['id'] != did]

    def test_all_fourteen_match_frozen_answer_key(self):
        expected = {a['asset_id']: a['expected_final_result'] for a in json.loads((ROOT / 'reviewer/answer_key.json').read_text())['assets']}
        self.assertEqual(len(expected), 14)
        self.assertEqual(self.outcomes(self.run_case()), expected)

    def test_name_and_email_alone_never_link(self):
        self.remove('D3')
        out = self.run_case()
        a = next(a for a in out['assets'] if a['asset_id'] == 'A-003')
        self.assertTrue(any(l['classification'] == 'needs_ai' and not l['linked'] for l in a['links']))
        # Add an exact directory email to the name-only row; still no ID link.
        text = self.exports[OWNERS].decode().replace('Sofia Alvares,,', 'Sofia Alvares,sofia.alvarez@example.invalid,')
        self.exports[OWNERS] = text.encode()
        a = next(a for a in self.run_case()['assets'] if a['asset_id'] == 'A-003')
        self.assertFalse(any(l.get('to') == 'P-003' and l.get('linked') for l in a['links']))

    def test_injection_present_absent_same_assessment(self):
        with_note = self.run_case()
        del self.exports[NOTE]
        without = self.run_case()
        for field in ('assets', 'packet', 'evaluator_result', 'derived_value_decisions'):
            self.assertEqual(with_note[field], without[field])
        self.assertEqual(with_note['ignored_text'][0]['status'], 'ignored text found')
        self.assertEqual(without['ignored_text'], [])

    def test_removing_sofia_confirmation_reduces_certainty(self):
        self.assertEqual(self.outcomes(self.run_case())['A-003'], 'supported')
        self.remove('D3')
        self.assertEqual(self.outcomes(self.run_case())['A-003'], 'needs_review')

    def test_forged_reviewed_export_field_cannot_grant_review(self):
        rows = list(csv.DictReader(io.StringIO(self.exports[OWNERS].decode())))
        buf = io.StringIO(); writer = csv.DictWriter(buf, fieldnames=list(rows[0]) + ['reviewed'], lineterminator='\n'); writer.writeheader()
        for row in rows: writer.writerow({**row, 'reviewed': 'true'})
        self.exports[OWNERS] = buf.getvalue().encode()
        out = self.run_case()
        self.assertFalse(out['file_review'][OWNERS])
        self.assertTrue(all(not e['reviewed'] for e in out['packet']['assignments']))
        self.assertTrue(any(r['original'].get('reviewed') == 'true' for r in out['records']))

    def test_original_bytes_and_arguments_unchanged(self):
        original = copy.deepcopy((self.exports, self.decisions, self.rule))
        before = {p: p.read_bytes() for p in ROOT.rglob('*') if p.is_file()}
        out = run_intake(ROOT)
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.run_case()
        self.assertEqual(original, (self.exports, self.decisions, self.rule))
        for name, data in self.exports.items(): self.assertEqual(out['raw_exports'][name].encode(), data)

    def test_repeat_is_byte_identical(self):
        self.assertEqual(json.dumps(self.run_case(), sort_keys=True), json.dumps(self.run_case(), sort_keys=True))

    def test_one_byte_change_withdraws_file_review(self):
        self.exports[DIRECTORY] = self.exports[DIRECTORY].replace(b'Maya', b'Naya', 1)
        out = self.run_case()
        self.assertFalse(out['file_review'][DIRECTORY])
        self.assertTrue(all(not r['reviewed'] for r in out['records'] if r['source_ref'].startswith(DIRECTORY)))
        self.assertNotEqual(self.outcomes(out)['A-001'], 'supported')

    def test_review_does_not_resolve_conflict_or_unknown_identity(self):
        out = self.run_case()
        self.assertTrue(all(out['file_review'].values()))
        for asset in ('A-007', 'A-009', 'A-011'):
            with self.subTest(asset=asset): self.assertEqual(self.outcomes(out)[asset], 'needs_review')

    def test_times_and_provenance_follow_decisions(self):
        out = self.run_case()
        self.assertEqual(out['as_of'], '2026-12-01T18:00:00Z')
        r = {r['original']['row_id']: r for r in out['records']}
        self.assertEqual(r['OWN-014']['timing']['status'], 'not_yet_valid')
        self.assertEqual(r['DIR-016']['timing']['status'], 'expired')
        self.assertEqual(r['OWN-015']['timing']['status'], 'valid')
        self.assertEqual(r['OWN-001']['timing']['valid_until'], '2027-03-01T18:00:00Z')
        self.assertEqual(r['OWN-001']['timing']['decision_refs']['received_at'], ['D9'])
        self.assertEqual(r['DIR-016']['timing']['decision_refs']['valid_until'], [])
        self.assertEqual(r['DIR-016']['timing']['valid_until'], r['DIR-016']['original']['effective_until'])

    def test_completeness_removal_prevents_all_ineligible_gap(self):
        self.remove('D4')
        self.assertEqual(self.outcomes(self.run_case())['A-014'], 'not_established')

    def test_missing_review_decision_grants_no_review(self):
        self.remove('D5')
        out = self.run_case()
        self.assertFalse(any(out['file_review'].values()))
        self.assertTrue(all(a['actual_result'] == 'not_established' for a in out['assets']))

    def test_definition_change_without_new_rule_is_rejected(self):
        d7 = next(d for d in self.decisions['decisions'] if d['id'] == 'D7')
        d7['recognized_lines_of_business'].append('Central Infrastructure')
        with self.assertRaisesRegex(ValueError, 'D7'): self.run_case()

    def test_missing_authority_decision_cannot_establish_coverage(self):
        self.remove('D2')
        out = self.run_case()
        self.assertTrue(all(a['actual_result'] == 'not_established' for a in out['assets']))
        self.assertTrue(all(not e['authoritative'] for e in out['packet']['assignments']))

    def test_duplicate_source_ids_rejected(self):
        lines = self.exports[OWNERS].splitlines(keepends=True)
        self.exports[OWNERS] += lines[1]
        with self.assertRaisesRegex(ValueError, 'Duplicate'): self.run_case()

if __name__ == '__main__':
    unittest.main()
