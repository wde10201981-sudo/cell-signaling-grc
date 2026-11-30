"""Offline characterization of reuse, not a full information-ownership evaluator.

The unchanged 0.1 pattern accepts account-shaped transport records. This probe
explicitly maps synthetic information-asset IDs into that shape solely to test
assignment logic. It does not establish semantic equivalence of the requirements.
"""
import copy
import hashlib
import json
from pathlib import Path
from .responsibility_assignment import evaluate

ROOT = Path(__file__).resolve().parent.parent


def load_cases():
    return json.loads((ROOT / 'examples/assignment_reuse_cases.json').read_text(encoding='utf-8'))


def run_probe():
    fixture = load_cases()
    pattern_path = ROOT / 'cell_signaling/responsibility_assignment.py'
    # Normalize Windows line endings when checking the unchanged source.
    actual = hashlib.sha256(pattern_path.read_text(encoding='utf-8').encode()).hexdigest()
    if actual != fixture['pattern_sha256']:
        raise ValueError('Assignment pattern changed; review this characterization baseline first.')
    results = []
    for case in fixture['cases']:
        packet = copy.deepcopy(fixture['base_packet'])
        packet['evidence'] = copy.deepcopy(case['evidence'])
        result = evaluate(fixture['rule'], packet)
        state = result['rows'][0]['outcome']
        results.append({'case_id': case['id'], 'assignment_facet': state,
                        'matches_facet_expectation': state == case['expected_assignment_facet'],
                        'business_line_condition': 'not_evaluated',
                        'whole_requirement': 'not_evaluated',
                        'limitation': case['limitation']})
    return {'synthetic': True, 'baseline_commit': fixture['baseline_commit'],
            'pattern_sha256': actual, 'results': results,
            'assignment_checks_match': all(r['matches_facet_expectation'] for r in results),
            'reuse_conclusion': 'assignment_logic_reusable_but_whole_requirement_not_supported',
            'expert_review_required': True,
            'limitations': ['No AI execution or source truth validation.',
                           'Legacy account fields are a test-only mapping, not a generic asset contract.',
                           'Owner eligibility and business-line affiliation are not evaluated.']}


def main():
    report = run_probe()
    print('SYNTHETIC REUSE PROBE — unchanged assignment evaluator')
    for row in report['results']:
        print(f"{row['case_id']}: assignment={row['assignment_facet']}; match={row['matches_facet_expectation']}; whole requirement=not_evaluated")
    print('Conclusion:', report['reuse_conclusion'])
    print('No model calls. No compliance approval. See docs/ASSIGNMENT-REUSE.md.')
    return int(not report['assignment_checks_match'])


if __name__ == '__main__':
    raise SystemExit(main())
