"""Local assessment histories keyed by organization, typed subject and requirement."""
from datetime import timedelta, timezone
import json
import sqlite3
import zlib
from hashlib import sha256

from .assessment_contract import digest, require
from .loop_work import advance
from .policy_evaluation import evaluate
from .requirements import Requirement
from .responsibility_assignment import timestamp

ROLES = dict(owner='Operations', reviewer='Assurance', approver='Governance')
CLEAR = ('supported', 'not_applicable')


class Portfolio:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS policy_schedule(key TEXT PRIMARY KEY, next_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS by_check ON policy_schedule(next_at);
            CREATE TABLE IF NOT EXISTS policy_sources(hash TEXT PRIMARY KEY, content BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS obligations(
                key TEXT PRIMARY KEY, org TEXT, namespace TEXT, subject_type TEXT, subject TEXT,
                requirement TEXT, fingerprint TEXT, cell TEXT, pattern TEXT, status TEXT,
                outcome TEXT, due TEXT, cycle INTEGER, seq INTEGER, head TEXT);
            CREATE INDEX IF NOT EXISTS by_asset ON obligations(org,namespace,subject_type,subject);
            CREATE INDEX IF NOT EXISTS by_requirement ON obligations(org,requirement,outcome);
            CREATE TABLE IF NOT EXISTS policy_events(
                key TEXT, seq INTEGER, data BLOB NOT NULL, checksum TEXT NOT NULL,
                PRIMARY KEY(key,seq)) WITHOUT ROWID;
        """)

    def close(self):
        self.db.close()

    def summary(self):
        return {field: dict(self.db.execute(f'SELECT {field},count(*) FROM obligations GROUP BY {field}'))
                for field in ('status', 'outcome', 'pattern')}

    def asset(self, org, namespace, subject_type, subject):
        return [dict(r) for r in self.db.execute("""SELECT * FROM obligations
            WHERE org=? AND namespace=? AND subject_type=? AND subject=? ORDER BY requirement""",
            (org, namespace, subject_type, subject))]

    def history(self, key):
        rows = self.db.execute("""SELECT e.seq,e.data,e.checksum,o.head,o.seq FROM obligations o
            LEFT JOIN policy_events e ON e.key=o.key WHERE o.key=? ORDER BY e.seq""", (key,))
        events, previous = [], ''
        for seq, data, checksum, head, count in rows:
            require(seq == len(events)+1 and checksum == self._hash(key, seq, previous, data),
                    'Corrupt event history')
            events.append(json.loads(zlib.decompress(data)))
            previous = checksum
        if events:
            require(previous == head and count == len(events), 'Journal head mismatch')
        return events

    @staticmethod
    def _hash(key, seq, previous, data):
        return sha256(f'{key}/{seq}/{previous}/'.encode() + data).hexdigest()

    def _save(self, history, result, state, kind, actor, note=''):
        key = result['workflow']
        seq = len(history)+1
        entry = dict(state=state, assessment=result, kind=kind, actor=actor, note=note)
        data = zlib.compress(json.dumps(entry, separators=(',', ':'), allow_nan=False).encode(), 1)
        prior = self.db.execute('SELECT head FROM obligations WHERE key=?', (key,)).fetchone()
        require(bool(prior) == bool(history), 'Duplicate or unknown obligation')
        head = self._hash(key, seq, prior[0] if prior else '', data)
        snapshot = result['snapshot']
        b = snapshot['definition']
        self.db.execute("""INSERT INTO obligations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(key) DO UPDATE SET status=excluded.status,outcome=excluded.outcome,
            due=excluded.due,cycle=excluded.cycle,seq=excluded.seq,head=excluded.head""",
            (key,b['organization'],b['scope']['namespace'],b['scope']['subject_type'],
             snapshot['subject'],b['id'],result['fingerprint'],b['responsible_cell'],b['pattern'],
             state['status'],result['outcome'],state['due'],state['cycle'],seq,head))
        self.db.execute('INSERT INTO policy_events VALUES(?,?,?,?)', (key,seq,data,head))
        if kind in ("monitored", "updated", "verified", "failed", "deviation"):
            self.db.execute("DELETE FROM policy_schedule WHERE key=? AND next_at<=?",
                            (key, timestamp(state["at"]).astimezone(timezone.utc).isoformat(timespec="microseconds")))
        return entry

    @staticmethod
    def _evaluate(req, subject, evidence, at):
        result = evaluate(req, subject, evidence, at)
        require(all(e['workflow'] == result['workflow'] and e['fingerprint'] == req.fingerprint
                    for e in evidence), 'Foreign evidence or revision')
        return result

    def seed(self, rows, at):
        """Register an atomic batch of new subject/requirement pairs."""
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for req, subject, evidence in rows:
                result = self._evaluate(req, subject, evidence, at)
                self.db.execute('INSERT OR IGNORE INTO policy_sources VALUES(?,?)',
                                (req.body['source']['sha256'], req.document_bytes))
                state = advance({}, 'baseline', at, 'Assurance', ROLES)
                if result['outcome'] not in CLEAR:
                    # Initial intake can open work without inventing an earlier healthy result.
                    state.update(status='open', cycle=1, due=(timestamp(at)+timedelta(days=7)).isoformat())
                self._save([], result, state, 'intake', 'Assurance')

    def _load(self, key):
        history = self.history(key)
        require(history, 'Unknown workflow')
        return history, history[-1]['state'], history[-1]['assessment']

    def observe(self, req, subject, evidence, at, actor):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            history, prior, old = self._load(req.workflow_key(subject))
            require(old['fingerprint'] == req.fingerprint, 'Different definition')
            result = self._evaluate(req, subject, evidence, at)
            clear = result['outcome'] in CLEAR
            if prior['status'] in ('pending', 'verified'):
                kind = 'verified' if clear else 'failed'
                if clear:
                    used = {e['id'] for h in history for e in h['assessment']['snapshot']['evidence']}
                    cutoff = timestamp(prior['at'])
                    require(not result['excluded'] and all(
                        e['id'] not in used and timestamp(e['received_at']) > cutoff
                        and timestamp(e['valid_from']) > cutoff for e in evidence),
                        'Fresh recovery proof required')
            elif prior['status'] == 'open':
                require(actor == ROLES['reviewer'] and timestamp(at) > timestamp(prior['at']),
                        'Expected a later assurance update')
                return self._save(history, result, dict(prior, at=at), 'updated', actor)
            else:
                kind = 'monitored' if clear else 'deviation'
            state = advance(prior, kind, at, actor, ROLES)
            return self._save(history, result, state, kind, actor)

    def _action(self, key, at, actor, note, kind):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            history, prior, result = self._load(key)
            state = advance(prior, kind, at, actor, ROLES, note)
            if kind == 'closed':
                snapshot = result['snapshot']
                body = snapshot['definition']
                source = self.db.execute('SELECT content FROM policy_sources WHERE hash=?',
                                         (body['source']['sha256'],)).fetchone()
                require(source, 'Missing source snapshot')
                checked = self._evaluate(Requirement(body, source[0]), snapshot['subject'],
                                         snapshot['evidence'], at)
                require(checked['outcome'] == result['outcome'] and
                        checked['findings'] == result['findings'] and not checked['excluded'],
                        'Evidence changed or expired')
                result = checked
            return self._save(history, result, state, kind, actor, note)

    def report(self, key, at, actor, note):
        return self._action(key, at, actor, note, 'reported')

    def approve(self, key, at, actor, note):
        return self._action(key, at, actor, note, 'closed')

    def escalate(self, key, at, actor):
        return self._action(key, at, actor, '', 'escalated')

    def schedule(self, key, next_at, actor):
        """Set one review reminder. No automatic work or approval is issued."""
        require(actor == ROLES['reviewer'], 'Assurance schedules reviews')
        when = timestamp(next_at)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            _, state, _ = self._load(key)
            require(when > timestamp(state['at']), 'Schedule after the last event')
            self.db.execute('INSERT OR REPLACE INTO policy_schedule VALUES(?,?)',
                            (key, when.astimezone(timezone.utc).isoformat(timespec='microseconds')))

    def due(self, as_of):
        when = timestamp(as_of).astimezone(timezone.utc).isoformat(timespec='microseconds')
        return [row[0] for row in self.db.execute(
            'SELECT key FROM policy_schedule WHERE next_at<=? ORDER BY next_at,key', (when,))]
