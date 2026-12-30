"""Draft evidence vocabulary and conservative checks on proposed interpretations.

A link target names an event or reference in the cited phrase. A link points
from the proposed duty to its prerequisite, triggering event or related term.
No inferred link is installed in the governance graph.
"""
import re

from .policy_patterns import validate as validate_parameters

REQUIRED = {
    'P01': ('assignment_record',),
    'P02': ('assignment_record', 'eligibility_record'),
    'P03': ('completion_log',),
    'P04': ('trigger_record', 'completion_log'),
    'P05': ('approval_record', 'activity_log'),
    'P06': ('first_role_identity', 'second_role_identity'),
    'P07': ('inventory_snapshot', 'reference_population'),
    'P08': ('trigger_record', 'retention_history'),
    'P09': ('measurement_record',),
    'P10': ('exception_record', 'authorization_record'),
    'P11': ('activity_log', 'coverage_record'),
    'P12': ('prerequisite_result', 'activity_log'),
    'P13': ('classification_record', 'taxonomy_version'),
    'P14': ('attribute_record',),
    'P15': ('trigger_record', 'notification_record'),
}
SUPPORTING = {
    'P01': ('account_inventory',),
    'P02': ('organization_chart',),
    'P03': ('review_schedule', 'account_inventory'),
    'P04': ('work_ticket',),
    'P05': ('authority_register',),
    'P06': ('role_directory',),
    'P07': ('reconciliation_report',),
    'P08': ('retention_schedule',),
    'P09': ('measurement_method',),
    'P10': ('risk_assessment',),
    'P11': ('monitoring_configuration',),
    'P12': ('workflow_definition',),
    'P13': ('classification_guidance',),
    'P14': ('scope_register',),
    'P15': ('recipient_directory',),
}


def _term(value):
    return isinstance(value, str) and bool(value) and value.strip() == value


def _links(code, links, quote, params):
    if not isinstance(links, list):
        return ['Expected a list of proposed links.']
    issues = []
    seen = set()
    for link in links:
        if (not isinstance(link, dict) or set(link) != {'type', 'target', 'quote'}
                or not all(_term(x) for x in link.values())):
            issues.append('Invalid link structure.')
            continue
        kind, target, phrase = link['type'], link['target'], link['quote']
        if phrase not in quote or target not in phrase:
            issues.append('Link requires a verbatim citation containing the target.')
            continue
        key = kind, target.casefold()
        if key in seen:
            issues.append('Duplicate relationship.')
        seen.add(key)
        literal = r'(?<!\w)' + re.escape(target) + r'(?!\w)'
        if kind in ('requires', 'precedes', 'triggered_by', 'applies_to', 'implemented_by',
                    'supported_by', 'accountable_to', 'related_to'):
            from .semantic_language import relationships
            if link not in relationships(code, quote, params):
                issues.append('Unsupported relationship direction or target.')
        elif kind == 'prerequisite':
            # Restrict causal claims to P12. Later actions in another clause
            # cannot become prerequisites simply because they were mentioned.
            if (code != 'P12' or params['prerequisite'].casefold() != target.casefold()
                    or not re.search(r'\b(?:requires?|after|following|depends on)\s+' + literal,
                                     phrase, re.I)):
                issues.append('Prerequisite lacks a matching dependency and explicit ordering.')
        elif kind == 'trigger':
            event = params.get('trigger', params.get('start_event'))
            if (not event or event.casefold() != target.casefold()
                    or not re.search(r'\b(?:of|from|after|upon|following|since)\s+' + literal,
                                     phrase, re.I)):
                issues.append('Trigger must match an explicit start event in the cited phrase.')
        elif kind != 'related':
            issues.append('Unknown relationship type.')
    return issues


def validate(code, required, supporting, links, actor, quote, params):
    """Return review findings. Evidence classes do not establish source truth."""
    if not isinstance(code, str) or code not in REQUIRED:
        return ['Unknown policy pattern.']
    if not _term(quote):
        return ['Missing or invalid obligation quotation.']
    issues = []
    try:
        validate_parameters(code, params)
    except (ValueError, TypeError):
        return ['Invalid policy parameters.']
    for label, values, allowed in (('required', required, REQUIRED[code]),
                                   ('supporting', supporting, SUPPORTING[code])):
        if not isinstance(values, list) or not all(_term(v) for v in values):
            issues.append(f'Invalid {label} evidence list.')
            continue
        if len(set(values)) != len(values):
            issues.append(f'Duplicate {label} evidence.')
        if set(values) - set(allowed):
            issues.append(f'Incompatible {label} evidence for {code}.')
        if label == 'required' and set(allowed) - set(values):
            issues.append(f'Missing mandatory evidence for {code}.')
    if actor is not None and (not _term(actor) or actor not in quote):
        issues.append('Actor must be an exact excerpt of the obligation.')
    if code == 'P15':
        if actor is None:
            issues.append('Identify the notifying actor for expert review.')
        elif _term(actor) and actor.casefold() == params['recipient'].casefold():
            issues.append('Verify the distinction between notifying actor and recipient.')
    if code in ('P04', 'P08', 'P15'):
        durations = re.findall(r'\b([0-9]+)\s+(hour|day|month|year)s?\b', quote, re.I)
        if durations and [(n, u.lower()) for n,u in durations] != [(str(params['amount']), params['unit'])]:
            issues.append('Duration differs from source or multiple intervals require review.')
    if code == 'P05':
        directions = set(re.findall(r'\b(before|after)\b', quote.lower()))
        if directions and directions != {params['timing']}:
            issues.append('Approval timing conflicts with the cited ordering.')
    return issues + _links(code, links, quote, params)
