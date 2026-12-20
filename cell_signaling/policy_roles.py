"""Reviewed snapshots for assignments, eligibility, approvals, duties and exceptions."""
from .assessment_contract import exact, require, strings, text
from .responsibility_assignment import timestamp


def examples():
    return {
        'P01': dict(responsibility='owner', parties=['A'], complete=True),
        'P02': dict(responsibility='owner', criterion='business', criterion_version='1',
                    definition_fingerprint='a'*64, eligibility={'A': True}, complete=True),
        'P05': dict(activity='release', authority='manager', approved_at='2026-01-01T00:00Z',
                    occurred_at='2026-01-02T00:00Z', complete=True),
        'P06': dict(first_role='requester', second_role='approver',
                    first=['A'], second=['B'], complete=True),
        'P10': dict(authority='risk', covered_requirement='R1', approved=True,
                    starts='2026-01-01T00:00Z', expires='2028-01-01T00:00Z'),
    }


def _ids(values):
    strings(values)
    require(all(v == v.strip() for v in values), 'Invalid party identifier')


def judge(code, p, f, now):
    """Use canonical case-sensitive party IDs. Completeness refers to the relevant register."""
    require(code in ('P01', 'P02', 'P05', 'P06', 'P10'), 'Unsupported role pattern')
    exact(f, examples()[code])
    complete = f.get('complete', False)
    require(type(complete) is bool, 'Expected Boolean completeness')
    for field in p.keys() & f.keys():
        require(text(f[field]), 'Expected named scope')
        if p[field] != f[field]:
            return 'not_established', 'Evidence differs from the required scope or authority.'
    if code == 'P01':
        _ids(f['parties'])
        n = len(f['parties'])
        if p['quantifier'] == 'exactly_one':
            if n > 1:
                return 'gap', 'Multiple assignees violate exclusive ownership.'
            if not complete:
                return 'not_established', 'Exclusive ownership requires a complete register.'
        if n:
            return 'supported', 'The required assignment count is established.'
        return ('gap' if complete else 'not_established'), 'No assignment recorded.'
    if code == 'P02':
        mapping = f['eligibility']
        require(isinstance(mapping, dict), 'Expected eligibility by assigned party')
        _ids(list(mapping))
        values = list(mapping.values())
        require(all(v is None or type(v) is bool for v in values), 'Invalid eligibility')
        if not values:
            return 'not_established', 'No assigned party to evaluate.'
        if p['quantifier'] == 'all':
            if False in values:
                return 'gap', 'At least one assigned party fails eligibility.'
            if complete and None not in values:
                return 'supported', 'All assigned parties qualify.'
        else:
            if True in values:
                return 'supported', 'An assigned party qualifies.'
            if complete and None not in values:
                return 'gap', 'No assigned party qualifies.'
        return 'not_established', 'Incomplete eligibility or assignment evidence.'
    if code == 'P05':
        event = timestamp(f['occurred_at'])
        require(event <= now, 'Future activity')
        if f['approved_at'] is None:
            return ('gap' if complete and p['timing'] == 'before' else 'not_established'), 'No approval recorded.'
        approval = timestamp(f['approved_at'])
        require(approval <= now, 'Future approval')
        if (approval < event if p['timing'] == 'before' else approval > event):
            return 'supported', 'Approval meets the ordering requirement.'
        return ('gap' if complete else 'not_established'), 'Correct approval order not demonstrated.'
    if code == 'P06':
        _ids(f['first'])
        _ids(f['second'])
        if set(f['first']).intersection(f['second']):
            return 'gap', 'An identity holds both duties.'
        if complete and f['first'] and f['second']:
            return 'supported', 'Both duty populations are disjoint.'
        return 'not_established', 'Both duties require complete identified populations.'
    require(type(f['approved']) is bool, 'Invalid exception decision')
    start = timestamp(f['starts'])
    end = timestamp(f['expires']) if f['expires'] is not None else None
    require(end is None or start < end, 'Invalid exception period')
    if not f['approved'] or start > now or (end is None and p['expiry_required']) or (end and now >= end):
        return 'gap', 'The asserted exception lacks current authorization.'
    return 'supported', 'Exception authorization is current for the specified requirement.'
