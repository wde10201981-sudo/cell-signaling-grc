"""Transactional local orchestration for the synthetic ownership population."""
import json
from collections import Counter
from datetime import timezone

from . import fleet_data as data, fleet_graph as graph, fleet_signals as signals, fleet_store as store
from .assessment_contract import digest, require, text
from .homeostasis import _scope
from .loop_evidence import assess, require_fresh
from .loop_example import rule
from .loop_work import advance
from .qualified_assignment import definition_fingerprint
from .responsibility_assignment import timestamp

ORG = 'DEMO'
ROLES = dict(owner='Operations', reviewer='Assurance', approver='Governance')


def _next_check(packet):
    now = timestamp(packet['evaluation_time'])
    changes = (timestamp(e[field]) for e in packet['assignments'] + packet['eligibility_evidence']
               for field in ('valid_from', 'received_at', 'valid_until') if not e['withdrawn'])
    future = min((d for d in changes if d > now), default=None)
    return future.astimezone(timezone.utc).isoformat(timespec='microseconds') if future else None


class Fleet:
    """One pinned demo organization, namespace, subject type and rule per database."""
    def __init__(self, path):
        self.db = store.connect(path)
        self._rule = rule()
        try:
            graph.init(self.db)
            signals.init(self.db)
            with self.db:
                self.db.execute('CREATE TABLE IF NOT EXISTS fleet_config(id INTEGER PRIMARY KEY, pin TEXT)')
                self.db.execute('''CREATE TABLE IF NOT EXISTS fleet_rules(
                    revision INTEGER PRIMARY KEY, rule_json TEXT, actor TEXT, at TEXT, note TEXT)''')
                self._load_rule()
                pin = digest([ORG, ROLES, self._rule])
                self.db.execute('INSERT OR IGNORE INTO fleet_config VALUES(1,?)', (pin,))
                require(self.db.execute('SELECT pin FROM fleet_config WHERE id=1').fetchone()[0] == pin,
                        'Different configuration. Review and migrate before continuing')
                self.db.execute('CREATE TABLE IF NOT EXISTS departures(party TEXT PRIMARY KEY, at TEXT)')
        except Exception:
            self.close()
            raise

    def _load_rule(self):
        head = self.db.execute('SELECT rule_json FROM fleet_rules ORDER BY revision DESC LIMIT 1').fetchone()
        if head:
            self._rule = json.loads(head[0])

    def _begin(self):
        self.db.execute('BEGIN IMMEDIATE')
        self._load_rule()
        require(self.db.execute('SELECT pin FROM fleet_config WHERE id=1').fetchone()[0]
                == digest([ORG, ROLES, self._rule]), 'Configuration mismatch')

    def revise_definition(self, criterion, revision, at, actor, note):
        """Apply a reviewed definition revision and reassess the whole pinned population."""
        require(actor == ROLES['approver'] and text(note), 'Governance review required')
        require(type(revision) is int and revision > 0, 'Positive revision required')
        with self.db:
            self._begin()
            head = self.db.execute('SELECT MAX(revision) FROM fleet_rules').fetchone()[0] or 0
            require(revision > head and criterion['version'] != self._rule['eligibility']['version'],
                    'New definition version required')
            proposed = dict(self._rule, eligibility=criterion)
            require(criterion['definition_fingerprint'] == definition_fingerprint(proposed),
                    'Wrong definition fingerprint')
            keys = self.db.execute('SELECT key FROM assets ORDER BY key').fetchall()
            require(keys, 'Seed first')
            root = signals.emit(self.db, 'changed', ORG, proposed['id'], revision, at,
                                {'definition': definition_fingerprint(proposed)})
            self.db.execute('INSERT INTO fleet_rules VALUES(?,?,?,?,?)',
                            (revision, json.dumps(proposed), actor, at, note))
            self.db.execute('UPDATE fleet_config SET pin=?', (digest([ORG, ROLES, proposed]),))
            counts = Counter()
            for (key,) in keys:
                packet = self.packet(key)
                packet['evaluation_time'] = at
                event = self._assessment(key, packet, ROLES['reviewer'], root,
                                         automatic=True, policy=proposed)
                counts[event['outcome']] += 1
        self._load_rule()
        return counts

    def close(self):
        self.db.close()

    def history(self, subject):
        return store.history(self.db, subject)

    def packet(self, subject):
        result = store.latest_assessment(self.db, subject)
        require(result is not None, 'Unknown asset')
        return result['input_snapshot']['packet']

    def seed(self, n):
        require(type(n) is int and n > 0, 'Positive population required')
        with self.db:
            self._begin()
            require(not self.db.execute('SELECT 1 FROM assets LIMIT 1').fetchone(), 'Already seeded')
            require(not self.db.execute('SELECT 1 FROM departures LIMIT 1').fetchone(), 'Seed first')
            for i in range(n):
                packet = data.baseline(i)
                result = assess(self._rule, packet)
                require(result['full_coverage_supported'], 'Unsupported baseline')
                self._save(packet['subjects'][0]['subject_id'], [], 'baseline',
                           packet['evaluation_time'], ROLES['reviewer'], result=result)

    def _receipt(self, event, at):
        """Deliver locally on first use. Failed deliveries must be retried by the monitor."""
        require(event, 'Missing prerequisite message')
        row = self.db.execute('SELECT status,attempts FROM fleet_outbox WHERE signal_id=?',
                              (event,)).fetchone()
        if row and row['status'] == 'queued' and not row['attempts']:
            signals.drain(self.db, at, first_only=True)
        receipt = self.db.execute('SELECT delivered_at FROM fleet_inbox WHERE signal_id=?',
                                  (event,)).fetchone()
        require(receipt and timestamp(receipt[0]) <= timestamp(at), 'Await message delivery')

    def _save(self, key, history, kind, at, actor, note='', result=None, parent=None):
        last = history[-1] if history else {}
        if kind in ('reported', 'verified', 'closed'):
            self._receipt(last.get('signal'), at)
        if kind == 'updated':
            require(actor == ROLES['reviewer'] and timestamp(at) > timestamp(last['state']['at']),
                    'Only a later assurance update is permitted')
            state = dict(last['state'], at=at)
        else:
            state = advance(last.get('state', {}), kind, at, actor, ROLES, note)
        if result:
            packet = result['input_snapshot']['packet']
            graph.index_packet(self.db, key, packet, self._rule)
            outcome = result['rows'][0]['whole_requirement']
            expires = _next_check(packet)
        else:
            outcome, expires = last['outcome'], last['expires']
        revision = len(history) + 1
        if kind == 'updated':
            # Keep the outstanding work item as the prerequisite for a report.
            parent = last.get('signal')
        parent = parent or last.get('signal')
        payload = dict(outcome=outcome, cycle=state['cycle'], owner=ROLES['owner'],
                       due=state['due'], requirement=self._rule['id'])
        if result:
            payload['assessment_hash'] = result['assessment_hash']
        route = {'deviation':'assigned', 'failed':'assigned', 'reported':'report',
                 'verified':'verified', 'closed':'closed', 'escalated':'escalate'}.get(kind)
        if route:
            event = signals.emit(self.db, route, ORG, key, revision, at, payload, parent)
            if kind != 'escalated':
                parent = event
            if route == 'assigned' and outcome == 'gap':
                signals.emit(self.db, 'risk', ORG, key, revision, at, payload, parent)
        entry = dict(org=ORG, subject=key, kind=kind, actor=actor, note=note, state=state,
                     assessment=result, expires=expires, outcome=outcome, signal=parent)
        store.append(self.db, key, len(history), entry)
        return entry

    def _assessment(self, key, packet, actor, parent=None, automatic=False, policy=None):
        history = self.history(key)
        require(history and _scope(packet) == _scope(history[0]['assessment']['input_snapshot']['packet']),
                'Unknown asset or scope change')
        state = history[-1]['state']
        at = packet['evaluation_time']
        if automatic:
            # A previously inactive appointment can start after the employee leaves.
            for person in sorted({p for row in packet['assignments'] for p in row['party_ids']}):
                departed = self.db.execute('SELECT at FROM departures WHERE party=?', (person,)).fetchone()
                if departed and timestamp(departed[0]) <= timestamp(at):
                    data.reflect_departure(packet, person, departed[0])
        result = assess(policy or self._rule, packet)
        supported = result['full_coverage_supported']
        for party in result['rows'][0]['party_results']:
            if party['outcome'] == 'supported':
                require(not self.db.execute('SELECT 1 FROM departures WHERE party=?',
                                            (party['party_id'],)).fetchone(),
                        'Cannot reinstate eligibility for a departed identity')
        if state['status'] == 'open':
            kind = 'updated'
        elif state['status'] in ('pending', 'verified'):
            if not supported:
                kind = 'failed'
            elif automatic:
                # Replaying an old snapshot must never certify recovery.
                kind = 'failed' if state['status'] == 'verified' else 'updated'
            else:
                require_fresh(result, state['at'], [e['assessment'] for e in history if e['assessment']])
                kind = 'verified'
        else:
            kind = 'monitored' if supported else 'deviation'
        return self._save(key, history, kind, at, actor, result=result, parent=parent)

    def terminate(self, party, revision, at):
        """One trusted identity feed event, atomic across every affected asset."""
        require(text(party), 'Party required')
        timestamp(at)
        counts = Counter()
        with self.db:
            self._begin()
            require(self.db.execute('SELECT 1 FROM assets LIMIT 1').fetchone(), 'Seed first')
            if not graph.claim(self.db, ORG, party, revision, {'at': at}):
                return counts
            previous = self.db.execute('SELECT at FROM departures WHERE party=?', (party,)).fetchone()
            require(not previous or timestamp(at) > timestamp(previous[0]), 'Backdated departure')
            self.db.execute('INSERT OR REPLACE INTO departures VALUES(?,?)', (party, at))
            root = signals.emit(self.db, 'termination', ORG, party, revision, at, {'party': party})
            for key in graph.affected(self.db, ORG, party):
                packet = self.packet(key)
                packet['evaluation_time'] = at
                seq = self.db.execute('SELECT revision FROM assets WHERE key=?', (key,)).fetchone()[0]
                parent = signals.emit(self.db, 'reassess', ORG, key, seq+1, at, {'party': party}, root)
                event = self._assessment(key, packet, ROLES['reviewer'], parent, automatic=True)
                counts[event['outcome']] += 1
        return counts

    def observe(self, packet, actor):
        with self.db:
            self._begin()
            require(isinstance(packet, dict) and packet.get('subjects'), 'Asset required')
            return self._assessment(packet['subjects'][0]['subject_id'], packet, actor)

    def report(self, subject, at, actor, note):
        with self.db:
            self._begin()
            return self._save(subject, self.history(subject), 'reported', at, actor, note)

    def approve(self, subject, at, actor, note):
        with self.db:
            self._begin()
            history = self.history(subject)
            require(history and history[-1]['kind'] == 'verified', 'Verify before closure')
            prior = history[-1]['assessment']
            packet = dict(prior['input_snapshot']['packet'], evaluation_time=at)
            result = assess(self._rule, packet)
            require(result['full_coverage_supported'] and result['rows'] == prior['rows'],
                    'Refresh changed or expired proof')
            return self._save(subject, history, 'closed', at, actor, note, result)

    def tick(self, at, unavailable=(), limit=1000):
        """Advance a bounded batch of due evidence checks, escalations and deliveries."""
        now = timestamp(at).astimezone(timezone.utc).isoformat(timespec='microseconds')
        counts = Counter()
        with self.db:
            self._begin()
            due = self.db.execute("""SELECT key FROM assets WHERE expires<=?
                                    AND julianday(at)<julianday(?) ORDER BY expires,key LIMIT ?""",
                                  (now, now, limit)).fetchall()
            for row in due:
                key = row[0]
                packet = self.packet(key)
                packet['evaluation_time'] = at
                self._assessment(key, packet, ROLES['reviewer'], automatic=True)
                counts['assessed'] += 1
            late = self.db.execute("""SELECT key FROM assets WHERE status='open' AND escalated=0
                                    AND julianday(due)<julianday(?) AND julianday(at)<julianday(?)
                                    ORDER BY due,key LIMIT ?""", (now, now, limit)).fetchall()
            for row in late:
                self._save(row[0], self.history(row[0]), 'escalated', at, ROLES['reviewer'])
                counts['escalated'] += 1
            counts['delivered'] = signals.drain(self.db, at, unavailable, limit)
        return dict(counts)

    def summary(self):
        return {name: dict(self.db.execute(f'SELECT {name},count(*) FROM assets GROUP BY {name}'))
                for name in ('status', 'outcome')} | {'signals': signals.stats(self.db)}
