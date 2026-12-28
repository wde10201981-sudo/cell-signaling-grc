"""Directed impact analysis over explicit mappings and current portfolio snapshots."""
from collections import Counter, defaultdict, deque
import json

from .assessment_contract import digest, require, text
from .requirements import revision_changes

# Edges follow the direction in which a change can affect a dependent.
ROUTES = {
    'regulation': {'policy', 'requirement'},
    'policy': {'requirement', 'standard'},
    'requirement': {'standard', 'control', 'requirement'},
    'standard': {'procedure', 'control', 'standard'},
    'procedure': {'control', 'procedure'},
    'control': {'execution', 'control', 'risk'},
    'execution': {'evidence', 'risk'},
    'evidence': {'risk'},
    'risk': {'action'},
    'action': set(),
}


def _node(node):
    require(isinstance(node, tuple) and len(node) == 2 and
            all(text(v) and v.strip() == v for v in node) and node[0] in ROUTES,
            'Expected a typed governance record')


class Impact:
    def __init__(self, portfolio):
        self.portfolio = portfolio
        self.db = portfolio.db
        self.db.execute("""CREATE TABLE IF NOT EXISTS impact_links(
            org TEXT, src TEXT, sid TEXT, dst TEXT, did TEXT,
            PRIMARY KEY(org,src,sid,dst,did)) WITHOUT ROWID""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS impact_reports(
            id TEXT PRIMARY KEY, body TEXT NOT NULL)""")

    def link(self, org, source, target):
        _node(source)
        _node(target)
        require(text(org) and org.strip() == org and source != target and
                target[0] in ROUTES[source[0]], 'Invalid dependency')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO impact_links VALUES(?,?,?,?,?)',
                            (org, *source, *target))

    def saved(self, identifier):
        row = self.db.execute('SELECT body FROM impact_reports WHERE id=?', (identifier,)).fetchone()
        require(row, 'Unknown impact report')
        report = json.loads(row[0])
        require(digest(report) == identifier, 'Impact report changed')
        return dict(report, report_id=identifier)

    def revision(self, before, after, limit=250000):
        fields = revision_changes(before, after)
        a, b = before.body, after.body
        change = dict(fields=fields, previous=before.fingerprint, proposed=after.fingerprint,
                      before=a, after=b)
        return self._trace(a['organization'], ('requirement', a['id']), limit, change=change)

    def trace(self, org, root, limit=250000):
        return self._trace(org, root, limit, change=None)

    def _trace(self, org, root, limit, *, change):
        _node(root)
        require(text(org) and org.strip() == org and type(limit) is int and limit > 0,
                'Expected organization and positive traversal budget')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            graph = defaultdict(set)
            for src, sid, dst, did in self.db.execute(
                    'SELECT src,sid,dst,did FROM impact_links WHERE org=?', (org,)):
                graph[src, sid].add((dst, did))
            if change:
                for version in ('before', 'after'):
                    for control in change[version]['controls']:
                        graph[root].add(('control', control))
            if root[0] == 'control':
                # A control change calls for review of each requirement using it.
                for source in list(graph):
                    if source[0] == 'requirement' and root in graph[source]:
                        graph[root].add(source)
                for row in self.db.execute('SELECT key FROM obligations WHERE org=?', (org,)):
                    snap = self.portfolio.history(row[0])[-1]['assessment']['snapshot']
                    if root[1] in snap['definition']['controls']:
                        graph[root].add(('requirement', snap['definition']['id']))
            paths = {root: [list(root)]}
            queue = deque([root])
            workflows = {}
            while queue:
                node = queue.popleft()
                if node[0] == 'requirement':
                    rows = self.db.execute("""SELECT key,fingerprint FROM obligations
                        WHERE org=? AND requirement=? ORDER BY key""", (org, node[1]))
                    for key, fingerprint in rows:
                        if change and node == root:
                            require(fingerprint == change['previous'], 'Portfolio revision mismatch')
                        event = self.portfolio.history(key)[-1]
                        result = event['assessment']
                        snap = result['snapshot']
                        definition = snap['definition']
                        require(result['workflow'] == key and result['fingerprint'] == fingerprint
                                and definition['organization'] == org and definition['id'] == node[1],
                                'Portfolio identity mismatch')
                        for control in definition['controls']:
                            graph[node].add(('control', control))
                        scope = definition['scope']
                        asset = [scope['namespace'], scope['subject_type'], snap['subject']]
                        workflows[key] = dict(asset=asset, requirement=node[1], workflow=key,
                            fingerprint=fingerprint, assessment=result['assessment_hash'],
                            prior_outcome=result['outcome'], cell=definition['responsible_cell'],
                            evidence=[dict(id=e['id'], sources=e['sources']) for e in snap['evidence']],
                            path=paths[node] + [['asset', asset], ['assessment', result['assessment_hash']]])
                        require(len(paths)+len(workflows) <= limit, 'Impact budget exceeded')
                for target in sorted(graph[node]):
                    if target in paths:
                        continue
                    require(len(paths)+len(workflows) < limit, 'Impact budget exceeded')
                    paths[target] = paths[node] + [list(target)]
                    queue.append(target)
            records = [dict(type=n[0], id=n[1], path=p) for n,p in paths.items() if n != root]
            report = dict(organization=org, root=list(root), change=change, records=records,
                          links=[[list(src), list(dst)] for src in sorted(paths)
                                 for dst in sorted(graph[src])],
                          counts=dict(Counter(r['type'] for r in records)),
                          assets=len({tuple(w['asset']) for w in workflows.values()}),
                          candidates=list(workflows.values()), status='review_required')
            identifier = digest(report)
            self.db.execute('INSERT OR IGNORE INTO impact_reports VALUES(?,?)',
                            (identifier, json.dumps(report, sort_keys=True)))
            return self.saved(identifier)
