"""Snapshot checks for inventories, measurements, activities and classifications."""
from decimal import Decimal
import operator

from .assessment_contract import exact, require, strings, text
from .policy_patterns import validate
from .responsibility_assignment import timestamp


def examples():
    """Synthetic authoritative facts for the example parameter sets."""
    return {
        'P07': dict(inventory='register', reference_population='discovery', expected=['A'],
                    recorded=['A'], inventory_complete=True, reference_complete=True),
        'P09': dict(metric='utilization', unit='percent', value='90.5'),
        'P11': dict(prohibited_activity='sharing', observed=False, complete=True),
        'P12': dict(activity='deploy', prerequisite='test', activity_at='2026-12-01T02:00:00Z',
                    passed_at='2026-12-01T01:00:00Z', complete=True),
        'P13': dict(taxonomy='data', taxonomy_version='1', category='internal'),
        'P14': dict(attribute='exposure', value='public'),
    }


def _check(f, names, flags=(), other=()):
    exact(f, (*names, *flags, *other))
    for key in names:
        require(text(f[key]) and f[key].strip() == f[key], f'Invalid {key}')
    for key in flags:
        require(type(f[key]) is bool, f'Expected boolean {key}')


def judge(code, p, f, now):
    """Evaluate one scoped snapshot. Unknown facts never prove absence."""
    unknown = ('not_established', 'Evidence does not establish this condition.')
    if code == 'P07':
        _check(f, ('inventory', 'reference_population'), ('inventory_complete', 'reference_complete'),
               ('expected', 'recorded'))
        for group in ('expected', 'recorded'):
            strings(f[group])
            require(all(x == x.strip() for x in f[group]), 'Untrimmed identifier')
        if any(p[k] != f[k] for k in ('inventory', 'reference_population')):
            return unknown
        missing = set(f['expected']) - set(f['recorded'])
        if missing and f['inventory_complete']:
            return 'gap', f'{len(missing)} known subjects absent from the complete inventory.'
        if f['expected'] and not missing and f['reference_complete']:
            return 'supported', 'Every subject in the reconciled reference population is recorded.'
        return unknown

    if code == 'P09':
        _check(f, ('metric', 'unit', 'value'))
        validate(code, dict(p, value=f['value']))
        if f['metric'] != p['metric'] or f['unit'] != p['unit']:
            return unknown
        compare = {'gt': operator.gt, 'ge': operator.ge, 'eq': operator.eq,
                   'lt': operator.lt, 'le': operator.le}[p['operator']]
        if compare(Decimal(f['value']), Decimal(p['value'])):
            return 'supported', 'Measurement satisfies the threshold.'
        return 'gap', 'Measurement violates the threshold.'

    if code == 'P11':
        _check(f, ('prohibited_activity',), ('observed', 'complete'))
        if f['prohibited_activity'] != p['prohibited_activity']:
            return unknown
        if f['observed']:
            return 'gap', 'Prohibited activity observed.'
        if f['complete']:
            return 'supported', 'Complete observation record establishes absence.'
        return unknown

    if code == 'P12':
        _check(f, ('activity', 'prerequisite'), ('complete',), ('activity_at', 'passed_at'))
        activity = timestamp(f['activity_at'])
        passed = None if f['passed_at'] is None else timestamp(f['passed_at'])
        if (f['activity'] != p['activity'] or f['prerequisite'] != p['prerequisite']
                or activity > now or (passed and passed > now)):
            return unknown
        if passed and passed < activity:
            return 'supported', 'Prerequisite passed before the activity.'
        if passed == activity:
            return 'needs_review', 'Timestamp precision cannot establish event order.'
        if f['complete']:
            return 'gap', 'Complete record shows no prior successful prerequisite.'
        return unknown

    if code == 'P13':
        _check(f, ('taxonomy', 'taxonomy_version', 'category'))
        if any(f[k] != p[k] for k in ('taxonomy', 'taxonomy_version')):
            return unknown
        if f['category'] == p['category']:
            return 'supported', 'Recorded category matches the required classification.'
        return 'gap', 'Recorded category differs from the required classification.'

    require(code == 'P14', 'Unsupported condition')
    _check(f, ('attribute', 'value'))
    if f['attribute'] != p['attribute']:
        return unknown
    target = p['target_requirement']
    if (f['value'] == p['expected']) == (p['operator'] == 'eq'):
        return 'supported', f'Condition holds. Evaluate {target} separately.'
    return 'not_applicable', f'Condition does not activate {target}.'
