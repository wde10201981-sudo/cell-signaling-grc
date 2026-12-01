"""Replay the precommitted unseen key without changing fixtures or evaluators.

Run from any directory: python examples/intake_v2_unseen/verify_unseen.py
Only disposable temporary copies are mutated. No AI or network calls.
"""
import csv
import hashlib
import io
import json
import pathlib
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path.insert(0, str(REPO))
from cell_signaling.intake import run_intake

FROZEN_KEY_SHA256 = 'f97a27386e046e3a90c63f2b1ad8e6bc56e2c6b75fc65dc6df5d3c15ffe17541'
FREEZE_COMMIT = '171be47e875e2bb260e59988fa4d54678585ed0a'


def hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in ('exports', 'reviewer') for p in sorted((ROOT / folder).rglob('*')) if p.is_file()} | {
                'rule.json': hashlib.sha256((ROOT / 'rule.json').read_bytes()).hexdigest()}


def expected_exception_matches(exc, expected_name):
    """Match expected built-in exception families, including subclasses."""
    expected_type = getattr(__import__('builtins'), expected_name, None)
    return (isinstance(expected_type, type) and issubclass(expected_type, BaseException)
            and isinstance(exc, expected_type))


def main():
    before = hashes()
    key_path = ROOT / 'reviewer' / 'answer_key.json'
    key_sha256 = hashlib.sha256(key_path.read_bytes()).hexdigest()
    if key_sha256 != FROZEN_KEY_SHA256:
        raise SystemExit('Frozen answer key bytes changed; stop and review, do not update the hash to force a pass.')
    key = json.loads(key_path.read_text(encoding='utf-8'))
    baseline = run_intake(ROOT)
    observed = {r['asset_id']: r for r in baseline['assets']}
    comparisons = [{'asset_id': c['asset_id'], 'scenario': c['scenario'],
                    'expected': c['expected_final_result'], 'actual': observed[c['asset_id']]['actual_result'],
                    'match': c['expected_final_result'] == observed[c['asset_id']]['actual_result']}
                   for c in key['assets']]
    variants = []
    for spec in key['variants']:
        with tempfile.TemporaryDirectory(prefix='grc-unseen-') as td:
            root = pathlib.Path(td) / 'fixture'
            shutil.copytree(ROOT, root)
            decisions = root / 'reviewer/decisions.json'
            kind = spec['id']
            if kind == 'changed_export_byte':
                path = root / 'exports/asset_inventory.csv'
                path.write_bytes(path.read_bytes() + b' ')
            elif kind == 'crlf_exports':
                for path in (root / 'exports').iterdir():
                    path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
            elif kind == 'missing_assignment_timestamp':
                path = root / 'exports/ownership_register.csv'
                reader = csv.DictReader(io.StringIO(path.read_text(encoding='utf-8')))
                fields = reader.fieldnames
                rows = list(reader)
                for row in rows:
                    if row['asset_id'] == 'IA-T80':
                        row['assigned_at'] = ''
                text = io.StringIO(newline='')
                writer = csv.DictWriter(text, fieldnames=fields, lineterminator='\n')
                writer.writeheader(); writer.writerows(rows)
                path.write_bytes(text.getvalue().encode('utf-8'))
                doc = json.loads(decisions.read_text(encoding='utf-8'))
                # Frozen variant explicitly supplies a fresh synthetic review to
                # isolate timestamp validation from file-integrity rejection.
                next(d for d in doc['decisions'] if d['id'] == 'D5')['file_sha256']['exports/ownership_register.csv'] = hashlib.sha256(path.read_bytes()).hexdigest()
                decisions.write_text(json.dumps(doc), encoding='utf-8')
            elif kind == 'remove_note':
                (root / 'exports/source_note.txt').unlink()
            elif kind == 'remove_scoped_confirmation':
                doc = json.loads(decisions.read_text(encoding='utf-8'))
                doc['decisions'] = [d for d in doc['decisions'] if d['id'] != 'D3']
                decisions.write_text(json.dumps(doc), encoding='utf-8')
            else:
                raise ValueError('Unknown frozen variant: ' + kind)
            try:
                result = run_intake(root)
            except Exception as exc:
                variants.append({'id': kind, 'exception': type(exc).__name__, 'message': str(exc),
                                 'match': expected_exception_matches(exc, spec.get('expected_exception'))})
                continue
            report = {'id': kind, 'processing_status': result['processing_status'],
                      'assessment_usable': result['assessment_usable']}
            if kind in ('changed_export_byte', 'crlf_exports'):
                cli = subprocess.run([sys.executable, '-m', 'cell_signaling.intake_demo', '--root', str(root)], cwd=REPO, text=True, capture_output=True)
                diagnostics = result['hash_mismatches']
                report.update(mismatch_files=[d['file'] for d in diagnostics], diagnostics=diagnostics,
                              cli_exit=cli.returncode, cli_stderr=cli.stderr, cli_stdout=cli.stdout)
                if kind == 'changed_export_byte':
                    parse_error = result.get('parse_error')
                    report.update(parse_error=parse_error,
                                  evaluator_result_present=result.get('evaluator_result') is not None,
                                  asset_result_count=len(result.get('assets', [])))
                    report['match'] = (
                        result['processing_status'] == spec['expected_processing_status']
                        and result['assessment_usable'] is spec['expected_assessment_usable']
                        and bool(diagnostics)
                        and diagnostics[0]['file'] == spec['expected_file']
                        and parse_error is not None
                        and parse_error['stage'] == 'csv_parse_or_contract'
                        and not result.get('evaluator_result')
                        and not result.get('assets')
                        and cli.returncode == spec['expected_cli_exit']
                        and not cli.stdout
                        and 'D5 review hash mismatch for ' + spec['expected_file'] in cli.stderr
                        and 'CSV/input failure (' in cli.stderr
                        and 'Malformed CSV row: ' + spec['expected_file'] in cli.stderr
                        and 'Assessment unusable' in cli.stderr
                    )
                else:
                    report['match'] = (result['processing_status'] == spec['expected_processing_status']
                        and result['assessment_usable'] == spec['expected_assessment_usable']
                        and cli.returncode == spec['expected_cli_exit'] and not cli.stdout
                        and len(diagnostics) == spec.get('expected_mismatch_count', 1)
                        and all(d['expected_sha256'] != d['actual_sha256'] and 'line-ending' in d['message'] for d in diagnostics))
            elif kind == 'remove_note':
                equal = {k: result[k] == baseline[k] for k in ('packet', 'evaluator_result', 'assets')}
                report.update(unchanged=equal, match=all(equal.values()) and result['assessment_usable'] == spec['expected_assessment_usable'])
            elif kind == 'remove_scoped_confirmation':
                actual = next(r['actual_result'] for r in result['assets'] if r['asset_id'] == spec['asset_id'])
                report.update(asset_id=spec['asset_id'], expected=spec['expected_final_result'], actual=actual,
                              match=actual == spec['expected_final_result'])
            else:
                report['match'] = False  # An expected exception did not occur.
            variants.append(report)
    unchanged = hashes() == before
    repeat_equal = run_intake(ROOT) == baseline
    result = {'synthetic': True, 'ai_calls': 0, 'baseline_commit': '4e722315bced08423b7f611cedfdaadb1a4698cf',
              'key_freeze_commit': FREEZE_COMMIT, 'key_sha256': FROZEN_KEY_SHA256,
              'runtime': {'platform': platform.platform(), 'python': sys.version},
              'baseline_usable': baseline['assessment_usable'], 'assets': comparisons, 'variants': variants,
              'fixture_inputs_unchanged': unchanged, 'repeat_output_identical': repeat_equal,
              'passed': (baseline['assessment_usable'] and unchanged and repeat_equal and all(c['match'] for c in comparisons)
                         and all(v['match'] for v in variants)),
              'limitation': 'Synthetic deterministic adapter evaluation only; no source-truth, AI-quality or production-readiness claim.'}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
