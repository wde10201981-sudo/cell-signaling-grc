"""Pure transitions for one local ownership workflow. Actors are supplied identities."""
from datetime import timedelta

from .assessment_contract import exact, require, text
from .responsibility_assignment import timestamp

# Each event defines its permitted prior states, resulting state and acting role.
_TRANSITIONS = {
    'baseline': ((None,), 'monitoring', 'reviewer'),
    'monitored': (('monitoring', 'closed'), 'monitoring', 'reviewer'),
    'deviation': (('monitoring', 'closed'), 'open', 'reviewer'),
    'escalated': (('open',), 'open', 'reviewer'),
    'reported': (('open',), 'pending', 'owner'),
    'failed': (('pending', 'verified'), 'open', 'reviewer'),
    'verified': (('pending', 'verified'), 'verified', 'reviewer'),
    'closed': (('verified',), 'closed', 'approver'),
}


def advance(state, kind, at, actor, roles, note=''):
    """Apply a permitted transition to a copy, retaining the prior history."""
    exact(roles, ('owner', 'reviewer', 'approver'))
    require(all(text(v) and v == v.strip() for v in roles.values())
            and len({v.casefold() for v in roles.values()}) == 3,
            'Three distinct named actors required')
    require(text(kind) and kind in _TRANSITIONS, 'Unknown event')
    allowed, status, role = _TRANSITIONS[kind]
    require(actor == roles[role], 'Event requires the assigned ' + role)
    require(isinstance(note, str), 'Note must be text')
    if kind in ('reported', 'closed'):
        require(text(note), 'Completion and closure require a note')
    now = timestamp(at)
    require(isinstance(state, dict), 'Expected workflow state')
    if state:
        exact(state, ('status', 'cycle', 'at', 'due', 'escalated', 'completed_at'))
        require(text(state['status']) and type(state['cycle']) is int and state['cycle'] >= 0,
                'Invalid workflow state')
        require(now > timestamp(state['at']), 'Event time must increase')
    require(state.get('status') in allowed, 'Invalid workflow transition')

    result = dict(state, status=status, at=at, cycle=state.get('cycle', 0))
    if status == 'monitoring':
        result.update(due=None, escalated=False, completed_at=None)
    elif kind in ('deviation', 'failed'):
        # A failed verification renews the work deadline within the same cycle.
        result.update(due=(now + timedelta(days=7)).isoformat(), escalated=False,
                      completed_at=None)
        if kind == 'deviation':
            result['cycle'] += 1
    elif kind == 'escalated':
        require(not state['escalated'] and now > timestamp(state['due']),
                'Only overdue work may be escalated once per deadline')
        result['escalated'] = True
    elif kind == 'reported':
        result['completed_at'] = at
    return result
