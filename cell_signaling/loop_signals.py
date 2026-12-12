"""Local ownership-loop delivery. The caller persists the returned signal history."""

from copy import deepcopy

from .engine import SignalBus
from .models import GRCCell, GRCSignal


# Transition -> signal type, sender, recipient.
_ROUTES = {
    'baseline': ('ownership.baseline_established', 'governance', 'governance'),
    'deviation': ('ownership.deviation_detected', 'governance', 'governance'),
    'reported': ('work.completion_reported', 'operations', 'governance'),
    'escalated': ('work.escalated', 'governance', 'operations'),
    'failed': ('recovery.failed', 'governance', 'governance'),
    'verified': ('recovery.verified', 'governance', 'governance'),
    'closed': ('work.closed', 'governance', 'operations'),
    'monitored': ('ownership.monitored', 'governance', 'governance'),
}


def _assign(cell, signal):
    yield GRCSignal('work.assigned', cell.cell_id, signal.payload,
                    parent_signal_id=signal.signal_id)


def route(kind: str, payload: dict) -> list[dict]:
    """Publish one transition and deliver any resulting assignment to operations."""
    if kind not in _ROUTES or not isinstance(payload, dict):
        raise ValueError('Expected a known ownership transition and a payload object')
    signal_type, source, destination = _ROUTES[kind]
    cells = {
        'governance': GRCCell('governance', 'Governance', 'Ownership assurance'),
        'operations': GRCCell('operations', 'Operations', 'Ownership remediation'),
    }
    bus = SignalBus()
    for trigger in ('deviation', 'failed'):
        bus.subscribe(_ROUTES[trigger][0], _assign)

    signals = bus.publish(cells[destination], GRCSignal(signal_type, source, payload))
    deliveries = []
    for signal in signals:
        target = destination
        if signal.signal_type == 'work.assigned':
            # The originating cell records the follow-up. Forward the same ID once.
            target = 'operations'
            bus.publish(cells[target], signal)
        deliveries.append({
            'signal_id': signal.signal_id,
            'parent_signal_id': signal.parent_signal_id,
            'signal_type': signal.signal_type,
            'source': signal.source,
            'destination': target,
            'payload': deepcopy(signal.payload),
        })
    return deliveries
