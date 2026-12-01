"""Run synthetic intake; compare with the separately frozen reviewer key."""
import argparse
import json
import sys
from pathlib import Path
from .intake import run_intake


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'examples/intake_v1')
    parser.add_argument('--json', action='store_true', help='Print the full audit output instead of the comparison table')
    args = parser.parse_args()

    try:
        result = run_intake(args.root)
    except (ValueError, UnicodeError, OSError, csv.Error) as exc:
        # Parse-only failures retain a concise CLI error rather than a traceback.
        print('Intake failed; no assessment result is usable: ' + str(exc), file=sys.stderr)
        raise SystemExit(1)

    mismatches = result.get('hash_mismatches', [])
    unusable = result.get('assessment_usable') is not True
    parse_error = result.get('parse_error')
    if mismatches or unusable or parse_error:
        for diagnostic in mismatches:
            print(diagnostic['message'], file=sys.stderr)
        if parse_error:
            print('CSV/input failure (' + parse_error['type'] + '): ' + parse_error['message'], file=sys.stderr)
        print('Assessment unusable: resolve integrity and input failures before interpreting coverage results.', file=sys.stderr)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        raise SystemExit(2)

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    # The mapper has already finished. The answer key never enters its input.
    key = json.loads((args.root / 'reviewer/answer_key.json').read_text())
    expected = {a['asset_id']: a['expected_final_result'] for a in key['assets']}
    print('SYNTHETIC INTAKE — no AI calls; no compliance approval')
    print('As-of: ' + result['as_of'] + ' (D8); receipt times: D9')
    print('Answer-key labels retained; its original evaluation_time is ' + key['evaluation_time'])
    mismatches_in_outcomes = []
    for row in result['assets']:
        aid = row['asset_id']; actual = row['actual_result']; reference = expected.get(aid)
        matched = actual == reference
        print(f'{aid}: expected={reference}; actual={actual}; match={matched}')
        if not matched:
            mismatches_in_outcomes.append(aid)
    missing = sorted(set(expected) - {r['asset_id'] for r in result['assets']})
    print('Mismatches: ' + (', '.join(mismatches_in_outcomes + missing) or 'none'))
    print('Intake holds remain distinct from the evaluator result; see --json for links and decision provenance.')
    if mismatches_in_outcomes or missing:
        raise SystemExit(1)


if __name__ == '__main__':
    # csv.Error is part of the CLI's parse-only failure boundary.
    import csv
    main()
