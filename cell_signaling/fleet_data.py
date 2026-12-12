"""Synthetic ownership snapshots. Only the evaluator decides the outcome.

Identity operations supplies a business-line eligibility record for each
assignee. Separate business attestations, where present, remain in force
when the identity record changes. This is exercise data, not a live feed.
"""
from copy import deepcopy
from datetime import timedelta
from functools import lru_cache

from .assessment_contract import require
from .loop_example import packet as example_packet
from .responsibility_assignment import timestamp

SHARED_PARTY = 'EMP-00124'
SHARED_COUNT = 47


@lru_cache(maxsize=1)
def _template():
    # Read the Phase 1 inputs once even when streaming a large inventory.
    return example_packet(1)


def _record(template, source, asset, at, quote, **fields):
    key = f'{source}/{asset}/{at}'
    return dict(template, id=key, source_ref='synthetic/' + key,
                subject_id=asset, valid_from=at, received_at=at,
                source_text=quote, quote=quote, **fields)


def _eligibility(asset, party, at, assertion='eligible', source='identity'):
    quote = f'{party} is {assertion} for business-line ownership of {asset}.'
    return _record(_template()['eligibility_evidence'][0], f'{source}/{party}',
                   asset, at, quote, assertion=assertion, party_id=party)


def _assign(data, owners, at):
    asset = data['subjects'][0]['subject_id']
    data['parties'] = [dict(id=p, kind='employee', source_ref=f'synthetic/directory/{p}')
                       for p in owners]
    quote = f"Information owners of {asset}: {', '.join(owners)}."
    data['assignments'] = [_record(_template()['assignments'][0], 'assignment',
                                   asset, at, quote, party_ids=owners)]
    data['eligibility_evidence'] = [_eligibility(asset, p, at) for p in owners]


def baseline(i):
    """Return one independently mutable day-one asset snapshot, indexed from zero."""
    require(type(i) is int and i >= 0, 'Expected a nonnegative asset index')
    asset = f'ASSET-{i:06d}'
    data = deepcopy(_template())
    data['subjects'][0].update(subject_id=asset, assignments_complete=not 37 <= i < 44,
                               assignment_inventory_ref=f'synthetic/owner-register/{asset}')
    owners = [SHARED_PARTY] if i < SHARED_COUNT else [f'EMP-{asset}']
    if i < 12:
        owners.append(f'DEPUTY-{asset}')
    at = data['evaluation_time']
    _assign(data, owners, at)
    if 44 <= i < SHARED_COUNT:
        data['eligibility_evidence'].append(
            _eligibility(asset, SHARED_PARTY, at, source='business'))
    return data


def _later(packet, at):
    require(len(packet['subjects']) == 1, 'Expected a single asset')
    require(timestamp(at) > timestamp(packet['evaluation_time']), 'Expected a later snapshot')
    data = deepcopy(packet)
    data['evaluation_time'] = at
    return data


def terminate(packet, party_id, at):
    """Replace the identity feed for an assigned party, retaining independent sources."""
    return reflect_departure(_later(packet, at), party_id)


def reflect_departure(data, party_id, occurred=None):
    """Apply the known identity-feed state to a new snapshot before assessment."""
    at = occurred or data['evaluation_time']
    require(any(party_id in r['party_ids'] for r in data['assignments']),
            'Termination must refer to an assigned owner')
    asset = data['subjects'][0]['subject_id']
    records = [r for r in data['eligibility_evidence']
               if not (r['party_id'] == party_id and
                       r['source_ref'].startswith('synthetic/identity/'))]
    negative = _eligibility(asset, party_id, at, 'ineligible')
    negative['valid_until'] = (timestamp(at) + timedelta(days=31)).isoformat()
    data['eligibility_evidence'] = records + [negative]
    return data


def repair(packet, at):
    """Simulate a reconciled owner register and fresh replacement evidence."""
    data = _later(packet, at)
    subject = data['subjects'][0]
    asset = subject['subject_id']
    subject.update(assignments_complete=True,
                   assignment_inventory_ref=f'synthetic/owner-register/{asset}/{at}')
    _assign(data, [f'REPLACEMENT-{asset}-{at}'], at)
    for record in data['assignments'] + data['eligibility_evidence']:
        record['valid_until'] = (timestamp(at) + timedelta(days=31)).isoformat()
    return data
