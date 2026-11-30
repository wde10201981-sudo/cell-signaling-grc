"""Deterministic assignment pattern over reviewed, normalized evidence.

No inference, source authentication, policy approval or delivery authorization.
Input assertions must be mapped/reviewed before entering this boundary.
"""
import copy
from datetime import datetime

from .assessment_contract import digest, exact, require, text
from .models import GRCRecord

VERSION = 'responsibility-assignment-0.1'
OUTCOMES = ('supported', 'gap', 'not_established', 'needs_review')


def timestamp(value):
    require(text(value), 'Timestamp required')
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('Invalid timestamp') from exc
    require(result.tzinfo is not None, 'Timestamp must include time zone')
    return result


def texts(values, allow_empty=False):
    require(isinstance(values, list) and all(text(v) for v in values), 'Expected text list')
    require(len(values) == len(set(values)), 'Duplicate values')
    require(allow_empty or bool(values), 'Empty scope')


def key(row):
    return (row['system_id'], row['account_id'])


def validate(rule, packet):
    exact(rule, ('id', 'version', 'pattern', 'source', 'responsibility', 'interpretation_status'))
    require(rule['pattern'] == VERSION, 'Unsupported pattern version')
    require(all(text(rule[k]) for k in ('id', 'version', 'responsibility')), 'Invalid rule identity')
    require(rule['interpretation_status'] == 'draft', 'This prototype accepts draft rules only')
    exact(rule['source'], ('document', 'section', 'quote', 'sha256'))
    require(all(text(v) for v in rule['source'].values()), 'Policy source required')
    exact(packet, ('organization', 'evaluation_time', 'expected_systems', 'inventory', 'accounts', 'parties', 'evidence'))
    require(text(packet['organization']), 'Organization required')
    now = timestamp(packet['evaluation_time'])
    texts(packet['expected_systems'])
    exact(packet['inventory'], ('complete', 'reconciled_systems', 'source_ref'))
    inv = packet['inventory']
    require(type(inv['complete']) is bool, 'Completeness must be boolean')
    texts(inv['reconciled_systems'], allow_empty=True)
    require(set(inv['reconciled_systems']) <= set(packet['expected_systems']), 'Inventory outside declared scope')
    require(isinstance(inv['source_ref'], str), 'Inventory reference must be text')
    if inv['complete']:
        require(text(inv['source_ref']) and set(inv['reconciled_systems']) == set(packet['expected_systems']),
                'Complete inventory requires reconciliation evidence for all systems')
    for name in ('accounts', 'parties', 'evidence'):
        require(isinstance(packet[name], list), name + ' must be a list')
    accounts = set()
    for a in packet['accounts']:
        exact(a, ('system_id', 'account_id'))
        require(all(text(v) for v in a.values()), 'Account identity required')
        require(a['system_id'] in packet['expected_systems'], 'Account outside scope')
        require(key(a) not in accounts, 'Duplicate account identity')
        accounts.add(key(a))
    parties = set()
    for p in packet['parties']:
        exact(p, ('id', 'kind', 'source_ref'))
        require(text(p['id']) and text(p['source_ref']) and p['kind'] in ('employee', 'group'), 'Invalid party')
        require(p['id'] not in parties, 'Duplicate party')
        parties.add(p['id'])
    evidence_ids = set()
    for e in packet['evidence']:
        exact(e, ('id', 'revision', 'organization', 'system_id', 'account_id', 'responsibility',
                  'assertion', 'party_ids', 'source_ref', 'source_text', 'quote', 'reviewed',
                  'authoritative', 'received_at', 'valid_from', 'valid_until', 'withdrawn'))
        for k in ('id', 'revision', 'organization', 'system_id', 'account_id', 'responsibility', 'source_ref'):
            require(text(e[k]), 'Evidence field required: ' + k)
        require(e['id'] not in evidence_ids, 'Duplicate evidence ID; supply one applicable revision per ID')
        evidence_ids.add(e['id'])
        require(e['organization'] == packet['organization'], 'Cross-organization evidence rejected')
        require(e['assertion'] in ('assigned', 'unassigned', 'not_stated'), 'Invalid assertion')
        texts(e['party_ids'], allow_empty=True)
        require(e['assertion'] == 'assigned' or not e['party_ids'], 'Only assignments may name parties')
        for k in ('reviewed', 'authoritative', 'withdrawn'):
            require(type(e[k]) is bool, k + ' must be boolean')
        require(isinstance(e['source_text'], str) and isinstance(e['quote'], str), 'Source text required')
        require(e['quote'] in e['source_text'], 'Quote is not present in source')
        if e['assertion'] != 'not_stated':
            require(text(e['quote']), 'Assignment or explicit absence requires quotation')
        start, end = timestamp(e['valid_from']), timestamp(e['valid_until'])
        require(start < end, 'Invalid evidence validity interval')
        timestamp(e['received_at'])
    return now, parties


def evaluate(rule, packet):
    """Return a fresh snapshot; malformed input raises ValueError, never a gap.

    valid_until is exclusive and supplied by the evidence-admissibility process;
    it is not a deadline or freshness threshold invented from the policy.
    """
    now, parties = validate(rule, packet)
    rows = []
    used = set()
    for account in packet['accounts']:
        assigned, absent, unresolved, relevant = [], [], [], []
        for e in packet['evidence']:
            if key(e) != key(account) or e['responsibility'] != rule['responsibility']:
                continue
            if (e['withdrawn'] or not e['reviewed'] or timestamp(e['received_at']) > now
                    or not timestamp(e['valid_from']) <= now < timestamp(e['valid_until'])):
                continue
            relevant.append(e['id'])
            if e['assertion'] == 'assigned':
                if e['party_ids'] and set(e['party_ids']) <= parties:
                    assigned.append(e['id'])
                else:
                    unresolved.append(e['id'])
            elif e['assertion'] == 'unassigned':
                # Non-authoritative negative evidence still raises a conflict with
                # positive evidence; it cannot establish a gap on its own.
                absent.append(e['id'])
        if unresolved or (assigned and absent):
            state, reason = 'needs_review', 'Unresolved party identity or incompatible assignment assertions.'
        elif assigned:
            state, reason = 'supported', 'Reviewed evidence establishes the required responsibility assignment.'
        elif any(e['id'] in absent and e['authoritative'] for e in packet['evidence']):
            state, reason = 'gap', 'Authoritative evidence explicitly establishes no responsibility assignment.'
        else:
            state, reason = 'not_established', 'Admissible evidence does not establish an assignment or its absence.'
        used.update(relevant)
        rows.append({**account, 'outcome': state, 'reason': reason, 'evidence_ids': relevant})
    counts = {s: sum(r['outcome'] == s for r in rows) for s in OUTCOMES}
    full = bool(rows) and packet['inventory']['complete'] and counts['supported'] == len(rows)
    result = {
        'pattern_version': VERSION, 'requirement_id': rule['id'], 'requirement_version': rule['version'],
        'input_hash': digest({'rule': rule, 'packet': packet}),
        'input_snapshot': copy.deepcopy({'rule': rule, 'packet': packet}),
        'rows': rows, 'counts': counts, 'full_coverage_supported': full,
        'inventory_complete': packet['inventory']['complete'],
        'unused_evidence_ids': [e['id'] for e in packet['evidence'] if e['id'] not in used],
        'status': 'draft_requires_review', 'delivery_ready': False,
        'limitation': 'Conditional on reviewed mappings, admissibility intervals and inventory completeness. Does not establish source truth or effective performance.'}
    result['assessment_hash'] = digest(result)
    return result


def is_current(result, rule, packet):
    """Check both snapshot integrity and dependency changes; no authorization."""
    payload = {k: v for k, v in result.items() if k != 'assessment_hash'}
    return (result.get('assessment_hash') == digest(payload)
            and result.get('input_hash') == digest({'rule': rule, 'packet': packet}))


def assessment_record(rule, packet):
    """Place the result into the cell's existing work_decisions record contract."""
    result = evaluate(rule, packet)
    return GRCRecord(record_id='assignment-' + result['assessment_hash'],
                     record_type='requirement_assessment', layer='work_decisions',
                     title='Responsibility assignment assessment', data=result, status='draft')
