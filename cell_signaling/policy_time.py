"""UTC time contracts. Calendar checks cover the last fully closed period."""
from calendar import monthrange
from datetime import datetime, timedelta, timezone

from .assessment_contract import exact, require
from .responsibility_assignment import timestamp

UTC = timezone.utc


def _shift(at, p, sign=1):
    unit, n = p['unit'], sign * p['amount']
    try:
        if unit in ('hour', 'day'):
            return at + timedelta(**{unit + 's': n})
        year, month = divmod(at.year * 12 + at.month - 1 + n * (12 if unit == 'year' else 1), 12)
        day = min(at.day, monthrange(year, month+1)[1])
        return at.replace(year=year, month=month+1, day=day)
    except OverflowError as exc:
        raise ValueError('Duration out of range') from exc


def _frequency(p, f, now, effective):
    exact(f, ('activity', 'events', 'complete'))
    require(f['activity'] == p['activity'] and isinstance(f['events'], list), 'Wrong activity or events')
    events = [timestamp(value).astimezone(UTC) for value in f['events']]
    require(len(set(events)) == len(events) and all(t <= now for t in events),
            'Duplicate or future completion')
    if p['window'] == 'rolling':
        require(p['anchor'] == 'as_of', 'Rolling window requires as_of anchor')
        start = _shift(now, p, -1)
        count = sum(start < t <= now for t in events)
    else:
        require(p['anchor'] == 'January 1 UTC', 'Unsupported calendar anchor')
        # Fixed epoch also aligns multi-year and multi-day windows across years.
        epoch = datetime(1970, 1, 1, tzinfo=UTC)
        if p['unit'] in ('hour', 'day'):
            delta = _shift(epoch, p) - epoch
            end = now - (now - epoch) % delta
        else:
            length = p['amount'] * (12 if p['unit'] == 'year' else 1)
            months = (now.year - 1970) * 12 + now.month - 1
            end = _shift(epoch, dict(amount=months // length * length, unit='month'))
        start = _shift(end, p, -1)
        count = sum(start <= t < end for t in events)
    if effective and start < effective:
        return 'not_established', 'No complete window under this revision.'
    reason = f"{count} distinct completions against minimum {p['minimum']} from {start.isoformat()}"
    if count >= p['minimum']:
        return 'supported', reason
    return ('gap' if f['complete'] else 'not_established'), reason


def judge(code, p, f, now, effective=None):
    """Judge one event pair or frequency snapshot, given validated parameters."""
    require(now.utcoffset() is not None, 'Timezone required')
    now = now.astimezone(UTC)
    require(isinstance(f, dict) and type(f.get('complete')) is bool, 'Explicit completeness required')
    if code == 'P03':
        return _frequency(p, f, now, effective)
    labels = {'P04': ('start_event', 'end_event'), 'P15': ('trigger', 'recipient'),
              'P08': ('record_type', 'start_event')}[code]
    exact(f, (*labels, 'started_at', 'ended_at', 'complete'))
    require(all(f[k] == p[k] for k in labels), 'Wrong event context')
    start = timestamp(f['started_at']).astimezone(UTC)
    end = timestamp(f['ended_at']).astimezone(UTC) if f['ended_at'] is not None else None
    require(start <= now and (end is None or end <= now), 'Future event')
    if end is not None and end < start:
        return 'needs_review', 'Completion predates trigger'
    deadline = _shift(start, p)
    reason = 'Boundary ' + deadline.isoformat()
    minimum = code == 'P08' and p['bound'] == 'minimum'
    if end is None:
        if not f['complete']:
            return 'not_established', 'Incomplete event history'
        if code == 'P08':
            return ('supported' if minimum or now <= deadline else 'gap'), 'Still retained. ' + reason
        return ('gap' if now > deadline else 'not_established'), 'No completion. ' + reason
    ok = end >= deadline if minimum else end <= deadline
    return ('supported' if ok else 'gap'), reason


def examples():
    common = dict(started_at='2026-12-30T00:00:00Z', ended_at='2026-12-31T00:00:00Z', complete=True)
    return {'P03': dict(activity='access_review', events=[common['ended_at']], complete=True),
            'P04': dict(start_event='opened', end_event='fixed', **common),
            'P08': dict(record_type='logs', start_event='created', **common),
            'P15': dict(trigger='incident', recipient='security', **common)}
