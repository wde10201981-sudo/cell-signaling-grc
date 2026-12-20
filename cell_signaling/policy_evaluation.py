"""Draft, single-subject decisions from independent, reviewed evidence bundles."""
from copy import deepcopy
import json

from . import policy_conditions, policy_roles, policy_time
from .assessment_contract import digest, exact, require, text
from .requirements import review_applies
from .responsibility_assignment import timestamp

VERSION = 'evaluation-1'
JUDGES = {code: module.judge for module, codes in (
    (policy_roles, ('P01','P02','P05','P06','P10')),
    (policy_time, ('P03','P04','P08','P15')),
    (policy_conditions, ('P07','P09','P11','P12','P13','P14'))
) for code in codes}


def _exclude(row, fingerprint, key, types, now):
    exact(row, ('id', 'fingerprint', 'workflow', 'sources', 'reviewed', 'authoritative',
                'withdrawn', 'received_at', 'valid_from', 'valid_until', 'facts'))
    for name in ('id', 'fingerprint', 'workflow'):
        require(text(row[name]) and row[name].strip() == row[name], 'Invalid evidence identity')
    for flag in ('reviewed', 'authoritative', 'withdrawn'):
        require(type(row[flag]) is bool, 'Expected Boolean evidence flag')
    sources = row['sources']
    require(isinstance(sources, dict) and all(text(k) and text(v) for k,v in sources.items()),
            'Expected evidence type to source reference mapping')
    require(isinstance(row['facts'], dict), 'Expected structured facts')
    start, end, received = map(timestamp, (row['valid_from'], row['valid_until'], row['received_at']))
    require(start < end, 'Empty validity interval')
    if row['workflow'] != key or row['fingerprint'] != fingerprint:
        return 'different subject or definition'
    if row['withdrawn'] or not row['reviewed'] or not row['authoritative']:
        return 'withdrawn or untrusted'
    if received > now or not start <= now < end:
        return 'unavailable at assessment time'
    if not set(types) <= sources.keys():
        return 'missing required source types'
    return None


def evaluate(requirement, subject, evidence, as_of, review=None):
    """Each bundle describes the same assessment instance. Never merge partial accounts."""
    body = requirement.body
    key = requirement.workflow_key(subject)
    now = timestamp(as_of)
    require(timestamp(body['effective_at']) <= now, 'Requirement not yet effective')
    require(isinstance(evidence, list), 'Expected evidence list')
    rows = deepcopy(evidence)
    require(json.loads(json.dumps(rows, allow_nan=False)) == rows, 'Expected JSON evidence')
    excluded, findings, seen = {}, [], set()
    code = body['pattern']
    for row in rows:
        reason = _exclude(row, requirement.fingerprint, key, body['evidence_types'], now)
        ident = row['id']
        require(ident not in seen, 'Duplicate evidence ID')
        seen.add(ident)
        if reason:
            excluded[ident] = reason
            continue
        facts = row['facts']
        received = timestamp(row['received_at'])
        times = {'P03': ('events',), 'P04': ('started_at', 'ended_at'),
                 'P05': ('occurred_at', 'approved_at'), 'P08': ('started_at', 'ended_at'),
                 'P12': ('activity_at', 'passed_at'), 'P15': ('started_at', 'ended_at')}
        for field in times.get(code, ()):
            values = facts.get(field) if field == 'events' else [facts.get(field)]
            require(isinstance(values, list) and all(t is None or timestamp(t) <= received
                                                    for t in values), 'Event after evidence receipt')
        options = {'effective': timestamp(body['effective_at'])} if code == 'P03' else {}
        outcome, reason = JUDGES[code](code, body['parameters'], facts, now, **options)
        findings.append(dict(id=ident, outcome=outcome, reason=reason))
    findings.sort(key=lambda item: item['id'])
    states = {f['outcome'] for f in findings} - {'not_established'}
    if not states:
        outcome = 'not_established'
    elif len(states) > 1 or 'needs_review' in states:
        outcome = 'needs_review'
    else:
        outcome = next(iter(states))
    snapshot = dict(definition=body, subject=subject, as_of=as_of, review=deepcopy(review),
                    evidence=sorted(rows, key=lambda item: item['id']))
    result = dict(version=VERSION, workflow=key, fingerprint=requirement.fingerprint,
                  pattern=code, outcome=outcome, findings=findings, excluded=excluded,
                  review_applies=review is not None and review_applies(requirement, review, as_of),
                  status='draft_requires_review', delivery_ready=False, snapshot=snapshot,
                  input_hash=digest(snapshot))
    if code == 'P14':
        result['target_requirement'] = body['parameters']['target_requirement']
    result['assessment_hash'] = digest(result)
    return result
