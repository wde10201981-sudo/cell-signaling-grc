"""Local, single-asset ownership lifecycle. Caller supplies trusted actor IDs and time."""
from copy import deepcopy

from .assessment_contract import digest, require
from .loop_evidence import assess, require_fresh
from .loop_signals import route
from .loop_store import Journal
from .loop_work import advance
from .qualified_assignment import SUBJECT_KEYS


def _scope(packet):
    subject = packet['subjects'][0]
    return dict(organization=packet['organization'],
                namespaces=sorted(packet['expected_namespaces']),
                **{key: subject[key] for key in SUBJECT_KEYS})


class OwnershipLoop:
    """One stream per database. Reopen after a concurrent update to review changes."""
    _key = 'ownership-v1'

    def __init__(self, path, rule, roles):
        self._rule = deepcopy(rule)
        self._roles = deepcopy(roles)
        self._journal = Journal(path)
        try:
            entries = self.history()
            if entries:
                require(entries[0]['roles'] == roles and
                        entries[0]['assessment']['input_snapshot']['rule'] == rule,
                        'Rule and roles are pinned to the baseline')
            self._revision = len(entries)
        except Exception:
            self.close()
            raise

    def close(self):
        self._journal.close()

    def history(self):
        return self._journal.history(self._key)

    def _read(self):
        entries = self.history()
        require(len(entries) == self._revision, 'Concurrent update. Reopen and review history')
        return entries

    def _record(self, entries, kind, at, actor, note='', result=None):
        prior = entries[-1]['state'] if entries else {}
        state = advance(prior, kind, at, actor, self._roles, note)
        scope = entries[0]['scope'] if entries else _scope(result['input_snapshot']['packet'])
        payload = dict(scope=scope, rule_hash=digest(self._rule), owner=self._roles['owner'],
                       cycle=state['cycle'], at=at, due=state.get('due'),
                       revision=len(entries)+1)
        if result:
            payload.update(outcome=result['rows'][0]['whole_requirement'],
                           assessment_hash=result['assessment_hash'])
        entry = dict(kind=kind, scope=scope, roles=deepcopy(self._roles), actor=actor,
                     note=note, state=state, assessment=result, signals=route(kind, payload))
        self._journal.append(self._key, len(entries), entry)
        self._revision += 1
        return entry

    def observe(self, packet, actor):
        entries = self._read()
        result = assess(self._rule, deepcopy(packet))
        snapshot = result['input_snapshot']['packet']
        supported = result['full_coverage_supported']
        if not entries:
            require(supported, 'Establish a supported baseline first')
            kind = 'baseline'
        else:
            require(_scope(snapshot) == entries[0]['scope'], 'Different monitoring scope')
            state = entries[-1]['state']
            if state['status'] in ('pending', 'verified'):
                if supported:
                    require_fresh(result, state['at'],
                                  [e['assessment'] for e in entries if e['assessment']])
                    kind = 'verified'
                else:
                    kind = 'failed'
            else:
                kind = 'monitored' if supported else 'deviation'
        return self._record(entries, kind, snapshot['evaluation_time'], actor, result=result)

    def report(self, at, actor, note):
        return self._record(self._read(), 'reported', at, actor, note)

    def escalate(self, at, actor):
        return self._record(self._read(), 'escalated', at, actor)

    def close_case(self, at, actor, note):
        entries = self._read()
        require(entries and entries[-1]['kind'] == 'verified', 'Verify before closure')
        verified = entries[-1]['assessment']
        packet = deepcopy(verified['input_snapshot']['packet'])
        packet['evaluation_time'] = at
        result = assess(self._rule, packet)
        require(result['full_coverage_supported'] and result['rows'] == verified['rows'],
                'Evidence changed or expired. Reassess before closure')
        return self._record(entries, 'closed', at, actor, note, result)
