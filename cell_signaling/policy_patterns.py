"""Versioned policy vocabulary. A valid parameter set carries no assurance judgment."""
from decimal import Decimal
import re
from types import MappingProxyType

from .assessment_contract import exact, require, text

VERSION = 'patterns-1'
_DURATION = {'amount': 'positive', 'unit': ('hour', 'day', 'month', 'year')}
_WINDOW = ('calendar', 'rolling')


def _pattern(name, **fields):
    return name, MappingProxyType(fields)


PATTERNS = MappingProxyType({
    'P01': _pattern('assignment', responsibility='text', quantifier=('at_least_one', 'exactly_one')),
    'P02': _pattern('eligibility', responsibility='text', criterion='text',
                    criterion_version='text', definition_fingerprint='hash',
                    quantifier=('at_least_one', 'all')),
    'P03': _pattern('frequency', activity='text', minimum='positive', window=_WINDOW,
                    anchor='text', **_DURATION),
    'P04': _pattern('timeliness', start_event='text', end_event='text', **_DURATION),
    'P05': _pattern('approval', activity='text', authority='text', timing=('before', 'after')),
    'P06': _pattern('separation_of_duties', first_role='text', second_role='text'),
    'P07': _pattern('completeness', inventory='text', reference_population='text'),
    'P08': _pattern('retention', record_type='text', start_event='text',
                    bound=('minimum', 'maximum'), **_DURATION),
    'P09': _pattern('threshold', metric='text', operator=('lt', 'le', 'eq', 'ge', 'gt'),
                    value='decimal', unit='text'),
    'P10': _pattern('exception', authority='text', covered_requirement='text', expiry_required='bool'),
    'P11': _pattern('prohibition', prohibited_activity='text'),
    'P12': _pattern('dependency', activity='text', prerequisite='text'),
    'P13': _pattern('classification', taxonomy='text', taxonomy_version='text', category='text'),
    'P14': _pattern('conditional_applicability', attribute='text', operator=('eq', 'ne'),
                    expected='text', target_requirement='text'),
    'P15': _pattern('notification', trigger='text', recipient='text', **_DURATION),
})


def validate(pattern, params):
    require(isinstance(pattern, str) and pattern in PATTERNS, 'Unknown policy pattern')
    name, fields = PATTERNS[pattern]
    exact(params, fields)
    for key, spec in fields.items():
        value = params[key]
        if isinstance(spec, tuple):
            valid = value in spec
        elif spec == 'positive':
            valid = type(value) is int and value > 0
        elif spec == 'bool':
            valid = type(value) is bool
        elif spec == 'hash':
            valid = isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value)
        elif spec == 'decimal':
            valid = (isinstance(value, str) and re.fullmatch(r'-?(0|[1-9][0-9]*)(\.[0-9]+)?', value)
                     and Decimal(value).is_finite())
        else:
            valid = spec == 'text' and text(value) and value.strip() == value
        require(valid, f'Invalid {name} parameter {key}')
    for a, b in (('first_role', 'second_role'), ('activity', 'prerequisite'),
                 ('start_event', 'end_event'), ('inventory', 'reference_population')):
        if a in params and b in params:
            require(params[a].casefold() != params[b].casefold(), f'{a} and {b} must differ')
