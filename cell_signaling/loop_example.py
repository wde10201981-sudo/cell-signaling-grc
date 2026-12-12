"""Synthetic single-asset snapshots for the ownership recovery exercise."""
import json
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def rule():
    return json.loads((EXAMPLES / 'qualified_assignment_rule.json').read_text(encoding='utf-8'))


def at(day):
    """Synthetic clock for the December 2026 exercise."""
    if type(day) is not int or not 1 <= day <= 28:
        raise ValueError('Expected a December exercise day from 1 through 28')
    return f'2026-12-{day:02d}T12:00:00Z'


def packet(day, outcome='supported'):
    """Produce evidence for an outcome without passing the answer to the evaluator."""
    when = at(day)
    date = when[:10]
    data = json.loads((EXAMPLES / 'qualified_assignment_input.json').read_text(encoding='utf-8'))
    data['evaluation_time'] = when
    for key in ('subjects', 'parties', 'assignments', 'eligibility_evidence'):
        data[key] = data[key][:1]

    if outcome in ('gap', 'needs_review'):
        quote = 'No information owner is assigned to business_line_owner.'
        absent = dict(data['assignments'][0], id='ABSENT-1', assertion='unassigned',
                      source_ref='synthetic/absence/1', party_ids=[], quote=quote, source_text=quote)
        if outcome == 'gap':
            data['assignments'] = []
            data['eligibility_evidence'] = []
        data['assignments'].append(absent)
    elif outcome == 'not_established':
        data['assignments'] = []
        data['eligibility_evidence'] = []
    elif outcome != 'supported':
        raise ValueError('Unknown synthetic outcome')

    for record in data['assignments'] + data['eligibility_evidence']:
        record['id'] += '-' + date
        record['source_ref'] += '/' + date
        record.update(valid_from=date + 'T09:00:00Z', received_at=date + 'T10:00:00Z',
                      valid_until='2027-01-01T00:00:00Z')
    return data
