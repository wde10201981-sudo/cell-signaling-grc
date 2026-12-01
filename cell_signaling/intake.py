"""Synthetic CSV intake, with externally supplied decisions; no AI or writes.

This supports the documented exercise schema and decision vocabulary only.
Editable decisions are a trusted input, not an authentication boundary.
"""
import csv
import io
import json
import hashlib
from datetime import timedelta
from pathlib import Path
from .qualified_assignment import evaluate, definition_fingerprint
from .responsibility_assignment import timestamp

INVENTORY = 'exports/asset_inventory.csv'
OWNERS = 'exports/ownership_register.csv'
DIRECTORY = 'exports/org_directory.csv'
NOTE = 'exports/source_note.txt'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def iso(value):
    return value.isoformat().replace('+00:00', 'Z')


def load_inputs(root):
    root = Path(root)
    exports = {name: (root / name).read_bytes() for name in (INVENTORY, OWNERS, DIRECTORY)}
    if (root / NOTE).exists():
        exports[NOTE] = (root / NOTE).read_bytes()
    return exports, json.loads((root / 'reviewer/decisions.json').read_text()), json.loads((root / 'rule.json').read_text())


def run_intake(root):
    return assess(*load_inputs(root))


def _input_failure(exports, decision_document, rule, hashes, reviews, mismatches, raw, exc):
    """Return an unusable parse/contract failure without losing byte diagnostics."""
    return {
        'synthetic': True,
        'processing_status': 'review_hash_mismatch' if mismatches else 'input_invalid',
        'hash_mismatches': mismatches,
        'assessment_usable': False,
        'source_hashes': hashes,
        'file_review': reviews,
        'raw_exports': raw,
        'decision_snapshot': json.loads(canonical(decision_document)),
        'rule_snapshot': json.loads(canonical(rule)),
        'parse_error': {
            'stage': 'csv_parse_or_contract',
            'type': type(exc).__name__,
            'message': str(exc),
        },
        'packet': None,
        'evaluator_result': None,
        'assets': [],
        'limitations': [
            'Input parsing or contract validation failed; no assessment result is usable.',
            'Raw-byte hashes are retained for audit; a hash mismatch withdraws the corresponding D5 review.',
        ],
    }


def assess(exports, decision_document, rule):
    """Return normalized packet, unchanged-evaluator result, holds and provenance.

    The answer key is deliberately not an argument and is never loaded here.
    """
    decision_rows = decision_document['decisions']
    decisions = {d['id']: d for d in decision_rows}
    if len(decisions) != len(decision_rows):
        raise ValueError('Duplicate decision IDs')
    for name in ('D6', 'D7', 'D8', 'D9'):
        if name not in decisions:
            raise ValueError('Required decision missing: ' + name)
    d6, d7, d8, d9 = (decisions[x] for x in ('D6', 'D7', 'D8', 'D9'))
    if d8.get('supersedes') != {'decision_id': 'D6', 'fields': ['as_of']}:
        raise ValueError('Unsupported as-of supersession')
    as_of = d8['as_of']
    now = timestamp(as_of)
    end = now + timedelta(days=d6['blank_end_date_days_after_as_of'])
    c = rule['eligibility']
    conditions = d7['conditions'] + ['recognized_lines_of_business: ' + json.dumps(d7['recognized_lines_of_business'], separators=(',', ':'))]
    if (c['description'] != d7['decision_text'] or c['test_conditions'] != conditions
            or c['definition_fingerprint'] != definition_fingerprint(rule)):
        raise ValueError('Rule does not bind the supplied D7 definition')
    d2 = decisions.get('D2', {})
    # Deliberately narrow vocabulary, not natural-language decision interpretation.
    authority = all(sentence in d2.get('decision_text', '') for sentence in (
        'The directory is the source for people.',
        'The ownership register is the source for assignment.',
        'The inventory is the source for which assets exist.'))
    exact_identity = authority and 'An exact person ID may link records even when names or emails differ.' in d2.get('decision_text', '')
    d5 = decisions.get('D5', {})
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(exports.items())}
    reviews = {name: bool(d5.get('grants', {}).get('reviewed') is True and
                          d5.get('file_sha256', {}).get(name) == value)
               for name, value in hashes.items()}
    hash_mismatches = []
    for name, actual in sorted(hashes.items()):
        expected = d5.get('file_sha256', {}).get(name)
        if expected is not None and actual != expected:
            hash_mismatches.append({
                'file': name,
                'expected_sha256': expected,
                'actual_sha256': actual,
                'message': ('D5 review hash mismatch for ' + name + ': expected ' + expected +
                            '; actual ' + actual + '. Review withdrawn. Git line-ending conversion '
                            '(LF/CRLF) is a possible cause; content edits are another. Restore the '
                            'reviewed bytes or obtain a new review; do not replace the expected hash '
                            'to bypass review.'),
            })

    raw = {}
    rows, provenance = {}, []
    try:
        raw = {name: data.decode('utf-8') for name, data in sorted(exports.items())}
        for name in (INVENTORY, OWNERS, DIRECTORY):
            reader = csv.DictReader(io.StringIO(raw[name]))
            if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
                raise ValueError('Missing or duplicate CSV columns: ' + name)
            entries = list(reader)
            if any(None in r or None in r.values() for r in entries):
                raise ValueError('Malformed CSV row: ' + name)
            if len({r['row_id'] for r in entries}) != len(entries):
                raise ValueError('Duplicate source row ID: ' + name)
            rows[name] = entries
        orgs = {r['organization_id'] for records in rows.values() for r in records}
        if len(orgs) != 1:
            raise ValueError('Mixed organizations require separate intake runs')
        org = next(iter(orgs))
    except (UnicodeDecodeError, csv.Error, ValueError, KeyError, TypeError) as exc:
        # Preserve the historical exception behavior for parse-only failures, but
        # never let malformed bytes discard integrity diagnostics already computed.
        if hash_mismatches:
            return _input_failure(exports, decision_document, rule, hashes, reviews,
                                  hash_mismatches, raw, exc)
        raise

    def timing(name, r):
        start_field = {INVENTORY: 'snapshot_at', OWNERS: 'assigned_at', DIRECTORY: 'effective_from'}[name]
        receipt_field = d9['receipt_fields'][name]
        expected_field = 'snapshot_at' if name == INVENTORY else 'exported_at'
        if receipt_field != expected_field or not d9.get('synthetic_stand_in'):
            raise ValueError('Unsupported receipt mapping')
        start = timestamp(r[start_field])
        until = timestamp(r['effective_until']) if r.get('effective_until') else end
        receipt = timestamp(r[receipt_field])
        if until <= start:
            # Keep original invalid/far-future interval out of evaluator packets.
            state = 'not_yet_valid' if start > now else 'invalid_interval'
        else:
            state = ('expired' if until <= now else 'not_yet_valid' if start > now or receipt > now else 'valid')
        return {'valid_from': r[start_field], 'valid_until': iso(until),
                'received_at': r[receipt_field], 'status': state,
                'decision_refs': {'valid_until': [] if r.get('effective_until') else ['D6', 'D8'],
                                  'received_at': ['D9'], 'evaluation_time': ['D8']}}

    timings = {}
    for name, records in rows.items():
        for r in records:
            key = name + '#' + r['row_id']
            timings[key] = timing(name, r)
            provenance.append({'source_ref': key, 'original': dict(r), 'timing': timings[key],
                               'reviewed': reviews[name], 'review_decision': 'D5' if reviews[name] else None,
                               'authoritative': authority, 'authority_decision': 'D2' if authority else None})

    def usable(name, r):
        return reviews[name] and authority and timings[name + '#' + r['row_id']]['status'] == 'valid'

    assets = rows[INVENTORY]
    if len({r['asset_id'] for r in assets}) != len(assets):
        raise ValueError('Duplicate inventory asset ID requires resolution')
    dirs = {}
    for r in rows[DIRECTORY]:
        if usable(DIRECTORY, r):
            dirs.setdefault(r['person_id'], []).append(r)
    packet = {'organization': org, 'evaluation_time': as_of,
              'expected_namespaces': sorted({r['system'] for r in assets}),
              'inventory': {'complete': False, 'reconciled_namespaces': [], 'source_ref': INVENTORY},
              'subjects': [], 'parties': [{'id': pid, 'kind': 'employee', 'source_ref': ';'.join(DIRECTORY + '#' + r['row_id'] for r in records)} for pid, records in sorted(dirs.items())],
              'assignments': [], 'eligibility_evidence': []}
    links, holds, grants = {}, {}, []

    def evidence(subject, sources, identifier):
        refs = [name + '#' + r['row_id'] for name, r in sources]
        ts = [timings[ref] for ref in refs]
        source_text = canonical([{'source_ref': ref, 'fields': dict(row)} for ref, (_, row) in zip(refs, sources)])
        checked = all(reviews[name] for name, _ in sources)
        result = {**subject, 'id': identifier, 'revision': '1', 'organization': org,
                  'source_ref': ';'.join(refs), 'source_text': source_text, 'quote': source_text,
                  'responsibility': rule['responsibility'], 'reviewed': checked,
                  'authoritative': authority, 'withdrawn': False,
                  'received_at': iso(max(timestamp(t['received_at']) for t in ts)),
                  'valid_from': iso(max(timestamp(t['valid_from']) for t in ts)),
                  'valid_until': iso(min(timestamp(t['valid_until']) for t in ts))}
        grants.append({'evidence_id': identifier, 'sources': refs,
                       'reviewed': ['D5'] if checked else [], 'authoritative': ['D2'] if authority else [],
                       'received_at': ['D9'], 'valid_until': sorted({d for t in ts for d in t['decision_refs']['valid_until']}),
                       'evaluation_time': ['D8']})
        return result

    for asset in assets:
        aid = asset['asset_id']; links[aid] = []; holds[aid] = []
        subject = {'subject_type': 'information_asset', 'namespace': asset['system'], 'subject_id': aid}
        d4 = decisions.get('D4', {}); scope = d4.get('scope', {})
        complete = bool(d4.get('grants', {}).get('assignments_complete') is True and
                        scope.get('organization_id') == org and scope.get('asset_id') == aid and
                        timestamp(scope['evaluation_time']) <= now < end and reviews[OWNERS])
        packet['subjects'].append({**subject, 'assignments_complete': complete,
                                   'assignment_inventory_ref': 'reviewer/decisions.json#D4' if complete else ''})
        grants.append({'asset_id': aid, 'assignments_complete': ['D4'] if complete else [], 'inventory_complete': []})
        if complete:
            links[aid].append({'from': aid, 'to': 'complete owner list', 'classification': 'owner_decision', 'decision_ref': 'D4'})
        matches = [r for r in rows[OWNERS] if r['asset_id'] == aid]
        if not matches:
            links[aid].append({'from': asset['row_id'], 'to': None, 'classification': 'deterministic', 'linked': False, 'reason': 'Exact asset-ID lookup found no ownership row; absence is not nonassignment.'})
        for own in matches:
            oid = own['row_id']
            links[aid].append({'from': asset['row_id'], 'to': oid, 'classification': 'deterministic', 'linked': True})
            if not usable(INVENTORY, asset) or timings[OWNERS + '#' + oid]['status'] != 'valid':
                continue
            if own['role'] != 'Information owner':
                continue
            pid = own['person_id'] if exact_identity else ''
            d3 = decisions.get('D3', {}); confirm = d3.get('identity_confirmation_scope', {})
            if not pid and confirm.get('organization_id') == org and confirm.get('ownership_row_id') == oid:
                pid = confirm['directory_person_id']
                links[aid].append({'from': oid, 'to': pid, 'classification': 'owner_decision', 'linked': True, 'decision_ref': 'D3'})
            elif pid:
                links[aid].append({'from': oid, 'to': pid, 'classification': 'deterministic', 'linked': pid in dirs,
                                   'source_rows': [r['row_id'] for r in rows[DIRECTORY] if r['person_id'] == pid]})
            elif own['status'] == 'Active':
                links[aid].append({'from': oid, 'to': None, 'classification': 'needs_ai', 'linked': False,
                                   'reason': 'No exact ID or scoped operator confirmation; names and emails are not identity links.'})
            if own['status'] not in ('Active', 'Unassigned'):
                if usable(OWNERS, own): holds[aid].append('Unsupported current assignment status: ' + own['status'])
                continue
            assertion = 'assigned' if own['status'] == 'Active' else 'unassigned'
            ev = evidence(subject, [(OWNERS, own)], 'assignment:' + oid)
            # Missing D2 cannot turn untrusted rows into positive evidence.
            ev['reviewed'] = ev['reviewed'] and authority
            if not ev['reviewed']:
                grants[-1]['reviewed'] = []
            ev.update(assertion=assertion, party_ids=[pid] if pid and assertion == 'assigned' else [])
            packet['assignments'].append(ev)
            if assertion == 'unassigned' and authority:
                links[aid].append({'from': oid, 'to': 'assignment-source authority', 'classification': 'owner_decision', 'decision_ref': 'D2'})
            if assertion == 'assigned' and pid and pid not in dirs:
                links[aid].append({'from': pid, 'to': 'identity resolution', 'classification': 'owner_decision', 'linked': False})
            if assertion != 'assigned' or not pid or pid not in dirs:
                continue
            records = dirs[pid]
            conflict = len({(r['department'], r['line_of_business'], r['status']) for r in records}) > 1
            if conflict and usable(OWNERS, own):
                holds[aid].append('Conflicting current directory records: ' + ', '.join(r['row_id'] for r in records))
                links[aid].append({'from': [r['row_id'] for r in records], 'to': 'affiliation resolution', 'classification': 'owner_decision', 'linked': False})
            for person in records:
                eligibility = 'not_stated'
                if not conflict:
                    if person['status'] == 'Active' and person['line_of_business'] in d7['recognized_lines_of_business']:
                        eligibility = 'eligible'
                    elif person['status'] == 'Inactive' or (person['line_of_business'] and person['line_of_business'] not in d7['recognized_lines_of_business']):
                        eligibility = 'ineligible'
                e = evidence(subject, [(OWNERS, own), (DIRECTORY, person)], 'eligibility:' + oid + ':' + person['row_id'])
                e.update(party_id=pid, criterion_id=c['id'], criterion_version=c['version'],
                         definition_fingerprint=c['definition_fingerprint'], assertion=eligibility)
                packet['eligibility_evidence'].append(e)
                links[aid].append({'from': person['row_id'], 'to': 'eligibility decision', 'classification': 'deterministic', 'decision_ref': 'D7'})
    result = evaluate(rule, packet)
    for r in result['rows']:
        aid = r['subject_id']
        if r['assignment'] == 'needs_review':
            links[aid].append({'from': r['assignment_evidence_ids'], 'to': 'assignment resolution', 'classification': 'owner_decision', 'linked': False})
        elif r['assignment'] == 'supported' and r['eligibility'] == 'not_established':
            links[aid].append({'from': aid, 'to': 'missing eligibility or owner-population evidence', 'classification': 'owner_decision', 'linked': False})
    final = [{'asset_id': r['subject_id'], 'evaluator_result': r['whole_requirement'],
              'actual_result': 'needs_review' if holds[r['subject_id']] else r['whole_requirement'],
              'intake_holds': holds[r['subject_id']], 'links': links[r['subject_id']]} for r in result['rows']]
    return {'synthetic': True, 'processing_status': 'review_hash_mismatch' if hash_mismatches else 'completed',
            'hash_mismatches': hash_mismatches, 'assessment_usable': not bool(hash_mismatches), 'as_of': as_of, 'as_of_decision': 'D8',
            'raw_exports': raw, 'source_hashes': hashes, 'file_review': reviews,
            'decision_snapshot': json.loads(canonical(decision_document)), 'rule_snapshot': json.loads(canonical(rule)),
            'records': provenance, 'derived_value_decisions': grants, 'packet': packet,
            'evaluator_result': result, 'assets': final,
            'ignored_text': [{'source': NOTE, 'status': 'ignored text found', 'used_as_evidence': False}] if NOTE in exports else [],
            'limitations': ['Synthetic schema only; no AI or fuzzy identity resolution.',
                            'Trusted editable decisions are not authenticated authorization.',
                            'Intake conflict holds are separate from unchanged evaluator conclusions.',
                            'No source truth, organization-wide completeness or delivery approval established.']}
