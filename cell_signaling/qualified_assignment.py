"""Compose assignment with source-backed party eligibility; no model calls.

Public inputs use typed subjects. The frozen assignment-0.1 evaluator remains
unchanged behind a lossless adapter. All results are draft evidence conclusions.
"""
import copy
import json
from .assessment_contract import digest, exact, require, text
from .responsibility_assignment import (
    evaluate as assignment_evaluate, VERSION as ASSIGNMENT_VERSION,
    OUTCOMES, timestamp, texts, is_current,
)
from .models import GRCRecord

VERSION = 'qualified-assignment-0.2'
SUBJECT_KEYS = ('subject_type', 'namespace', 'subject_id')
COMMON = ('id', 'revision', 'organization', 'source_ref', 'source_text', 'quote',
          'reviewed', 'authoritative', 'received_at', 'valid_from', 'valid_until', 'withdrawn')


def definition_fingerprint(rule):
    """SHA-256 of canonical JSON for the exact eligibility definition.

    Reuses digest(): sorted object keys, compact separators, ensure_ascii=True,
    UTF-8 bytes, and no NaN. No trimming, case folding or prose normalization.
    Ordered test_conditions are definition data, not executable instructions.
    Effective responsibility and owner quantifier are also bound so changing
    those test conditions cannot reuse evidence from a different interpretation.
    The stored fingerprint itself is deliberately excluded from its own hash.
    """
    c = rule['eligibility']
    return digest({
        'id': c['id'], 'version': c['version'], 'description': c['description'],
        'definition_ref': c['definition_ref'],
        'test_conditions': {'criterion_conditions': c['test_conditions'],
                            'responsibility': rule['responsibility'],
                            'owner_quantifier': rule['owner_quantifier']},
    })


def subject_key(row):
    return tuple(row[k] for k in SUBJECT_KEYS)


def subject_identity(row):
    require(all(text(row[k]) for k in SUBJECT_KEYS), 'Typed subject identity required')
    return {'system_id': row['namespace'],
            'account_id': json.dumps([row['subject_type'], row['subject_id']], separators=(',', ':'))}


def admissible(e, now):
    return (e['reviewed'] and not e['withdrawn'] and timestamp(e['received_at']) <= now
            and timestamp(e['valid_from']) <= now < timestamp(e['valid_until']))


def validate_and_adapt(rule, packet):
    exact(rule, ('id', 'version', 'pattern', 'source', 'responsibility',
                 'interpretation_status', 'eligibility', 'owner_quantifier'))
    require(rule['pattern'] == VERSION, 'Unsupported qualified pattern')
    require(rule['owner_quantifier'] == 'at_least_one', 'Only explicit at_least_one interpretation supported')
    exact(rule['eligibility'], ('id', 'version', 'description', 'definition_ref',
                                'test_conditions', 'definition_fingerprint'))
    require(all(text(rule['eligibility'][k]) for k in
                ('id', 'version', 'description', 'definition_ref', 'definition_fingerprint')),
            'Eligibility definition required')
    texts(rule['eligibility']['test_conditions'])
    exact(packet, ('organization', 'evaluation_time', 'expected_namespaces', 'inventory',
                   'subjects', 'parties', 'assignments', 'eligibility_evidence'))
    texts(packet['expected_namespaces'])
    require(all(isinstance(packet[k], list) for k in ('subjects','parties','assignments','eligibility_evidence')),
            'Record collections must be lists')
    exact(packet['inventory'], ('complete', 'reconciled_namespaces', 'source_ref'))
    old_rule = {k: copy.deepcopy(rule[k]) for k in
                ('id','version','source','responsibility','interpretation_status')}
    old_rule['pattern'] = ASSIGNMENT_VERSION
    inv = packet['inventory']
    old = {'organization': packet['organization'], 'evaluation_time': packet['evaluation_time'],
           'expected_systems': packet['expected_namespaces'],
           'inventory': {'complete': inv['complete'], 'reconciled_systems': inv['reconciled_namespaces'],
                         'source_ref': inv['source_ref']},
           'accounts': [], 'parties': copy.deepcopy(packet['parties']), 'evidence': []}
    for s in packet['subjects']:
        exact(s, SUBJECT_KEYS + ('assignments_complete', 'assignment_inventory_ref'))
        require(type(s['assignments_complete']) is bool, 'Assignment completeness must be boolean')
        require(isinstance(s['assignment_inventory_ref'], str), 'Assignment inventory reference must be text')
        require(not s['assignments_complete'] or text(s['assignment_inventory_ref']),
                'Complete assignment population needs a reference')
        old['accounts'].append(subject_identity(s))
    ids = set()
    for e in packet['assignments']:
        exact(e, COMMON + SUBJECT_KEYS + ('responsibility','assertion','party_ids'))
        converted = {k: copy.deepcopy(e[k]) for k in COMMON + ('responsibility','assertion','party_ids')}
        converted.update(subject_identity(e))
        old['evidence'].append(converted)
        require(text(e['id']), 'Assignment evidence ID required')
        require(e['id'] not in ids, 'Duplicate evidence ID')
        ids.add(e['id'])
    now = timestamp(packet['evaluation_time'])
    for e in packet['eligibility_evidence']:
        # Missing fingerprints are valid legacy/wrong-context evidence, not
        # processing errors. Unknown fields still fail the strict contract.
        fingerprint_keys = ('definition_fingerprint',) if isinstance(e, dict) and 'definition_fingerprint' in e else ()
        exact(e, COMMON + SUBJECT_KEYS + ('responsibility','party_id','criterion_id','criterion_version','assertion') + fingerprint_keys)
        require(e.get('definition_fingerprint') is None or isinstance(e['definition_fingerprint'], str),
                'Evidence definition fingerprint must be text or null')
        subject_identity(e)
        for k in ('id','revision','organization','source_ref','responsibility','party_id','criterion_id','criterion_version'):
            require(text(e[k]), 'Eligibility identity field required: ' + k)
        require(e['id'] not in ids, 'Duplicate evidence ID across collections')
        ids.add(e['id'])
        require(e['organization'] == packet['organization'], 'Cross-organization evidence rejected')
        require(e['assertion'] in ('eligible','ineligible','not_stated'), 'Invalid eligibility assertion')
        for k in ('reviewed','authoritative','withdrawn'):
            require(type(e[k]) is bool, k + ' must be boolean')
        require(isinstance(e['source_text'], str) and isinstance(e['quote'], str), 'Text and quotation required')
        require(e['quote'] in e['source_text'], 'Eligibility quotation not in source')
        require(e['assertion'] == 'not_stated' or text(e['quote']), 'Eligibility assertion needs exact quotation')
        require(timestamp(e['valid_from']) < timestamp(e['valid_until']), 'Invalid eligibility interval')
        timestamp(e['received_at'])
    # Frozen evaluator validates organization, scoped identities, parties, source
    # structure, duplicate subjects, inventory and all assignment assertions.
    assignment = assignment_evaluate(old_rule, old)
    return now, assignment


def assess_party(records):
    positive = [e for e in records if e['assertion'] == 'eligible']
    negative = [e for e in records if e['assertion'] == 'ineligible']
    if positive and negative:
        return 'needs_review'
    if positive:
        return 'supported'
    if any(e['authoritative'] for e in negative):
        return 'gap'
    return 'not_established'


def evaluate(rule, packet):
    now, assignment = validate_and_adapt(rule, packet)
    rows, used = [], set()
    criterion = rule['eligibility']
    expected_fingerprint = definition_fingerprint(rule)
    # A stale caller-supplied criterion fingerprint must not authorize reuse.
    definition_matches = criterion['definition_fingerprint'] == expected_fingerprint
    party_directory = {p['id'] for p in packet['parties']}
    for subject, base in zip(packet['subjects'], assignment['rows']):
        assigned_ids = set()
        for e in packet['assignments']:
            if (e['id'] in base['evidence_ids'] and e['assertion'] == 'assigned'):
                assigned_ids.update(e['party_ids'])
        parties = []
        for party in sorted(assigned_ids):
            records = [e for e in packet['eligibility_evidence']
                       if subject_key(e) == subject_key(subject)
                       and e['party_id'] == party and e['responsibility'] == rule['responsibility']
                       and e['criterion_id'] == criterion['id'] and e['criterion_version'] == criterion['version']
                       and definition_matches
                       and e.get('definition_fingerprint') == expected_fingerprint
                       and admissible(e, now)]
            used.update(e['id'] for e in records)
            parties.append({'party_id': party,
                            'outcome': assess_party(records) if party in party_directory else 'needs_review',
                            'evidence_ids': [e['id'] for e in records]})
        states = [p['outcome'] for p in parties]
        # Conservative disagreement precedence: keep conflicts visible even if
        # another owner would otherwise satisfy the existential interpretation.
        if 'needs_review' in states:
            eligibility = 'needs_review'
        elif 'supported' in states:
            eligibility = 'supported'
        elif states and all(s == 'gap' for s in states) and subject['assignments_complete']:
            eligibility = 'gap'
        else:
            eligibility = 'not_established'
        if base['outcome'] == 'needs_review' or eligibility == 'needs_review':
            whole, reason = 'needs_review', 'Assignment or eligibility evidence needs resolution.'
        elif base['outcome'] == 'gap':
            whole, reason = 'gap', 'Authoritative evidence establishes no required assignment.'
        elif base['outcome'] != 'supported':
            whole, reason = 'not_established', 'Assignment has not been established.'
        elif eligibility == 'supported':
            whole, reason = 'supported', 'At least one assigned party meets the stated eligibility condition.'
        elif eligibility == 'gap':
            whole, reason = 'gap', 'All parties in the complete assignment population are explicitly ineligible.'
        else:
            whole, reason = 'not_established', 'No eligible assigned party established; absence of other owners is not assumed.'
        rows.append({**{k: subject[k] for k in SUBJECT_KEYS},
                     'assignment': base['outcome'], 'assignment_evidence_ids': base['evidence_ids'],
                     'eligibility': eligibility, 'party_results': parties,
                     'whole_requirement': whole, 'reason': reason})
    counts = {s: sum(r['whole_requirement'] == s for r in rows) for s in OUTCOMES}
    result = {'pattern_version': VERSION, 'requirement_id': rule['id'], 'requirement_version': rule['version'],
              'input_hash': digest({'rule': rule, 'packet': packet}),
              'input_snapshot': copy.deepcopy({'rule': rule, 'packet': packet}),
              'rows': rows, 'counts': counts, 'inventory_complete': packet['inventory']['complete'],
              'full_coverage_supported': bool(rows) and packet['inventory']['complete'] and counts['supported'] == len(rows),
              'unused_assignment_ids': assignment['unused_evidence_ids'],
              'unused_eligibility_ids': [e['id'] for e in packet['eligibility_evidence'] if e['id'] not in used],
              'status': 'draft_requires_review', 'delivery_ready': False,
              'limitation': 'Draft interpretation. Conditional on reviewed mappings, eligibility definitions, source truth and population completeness; no operational effectiveness determination.'}
    result['assessment_hash'] = digest(result)
    return result


def assessment_record(rule, packet):
    result = evaluate(rule, packet)
    return GRCRecord('qualified-' + result['assessment_hash'], 'requirement_assessment',
                     'work_decisions', 'Qualified responsibility assessment', result, status='draft')
