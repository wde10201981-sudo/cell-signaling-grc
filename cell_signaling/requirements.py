"""Atomic policy obligations, exact text provenance and revision-bound review."""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from . import policy_patterns as patterns
from .assessment_contract import digest, exact, require, strings, text
from .fleet_signals import CELLS
from .models import GRCRecord
from .responsibility_assignment import timestamp

VERSION = 'requirement-1'
FIELDS = ('schema', 'catalog', 'organization', 'id', 'revision', 'previous', 'effective_at',
          'source', 'scope', 'responsible_cell', 'statement', 'rationale', 'pattern',
          'parameters', 'evidence_types', 'controls')


def _names(record, keys):
    for key in keys:
        value = record[key]
        require(text(value) and value == value.strip(), f'Invalid {key}')


def _validate(body):
    exact(body, FIELDS)
    require(body['schema'] == VERSION and body['catalog'] == patterns.VERSION,
            'Unsupported contract or catalog')
    _names(body, ('organization', 'id', 'statement', 'rationale', 'responsible_cell'))
    require(body['responsible_cell'] in CELLS, 'Unknown cell')
    require(type(body['revision']) is int and body['revision'] >= 1, 'Invalid revision')
    if body['revision'] == 1:
        require(body['previous'] is None, 'Unexpected predecessor')
    else:
        require(text(body['previous']) and re.fullmatch('[0-9a-f]{64}', body['previous']),
                'Missing predecessor fingerprint')
    timestamp(body['effective_at'])
    scope = body['scope']
    exact(scope, ('subject_type', 'namespace', 'population'))
    _names(scope, scope)
    source = body['source']
    exact(source, ('document', 'version', 'section', 'quote', 'sha256'))
    _names(source, ('document', 'version', 'section'))
    require(text(source['quote']) and text(source['sha256']) and
            re.fullmatch('[0-9a-f]{64}', source['sha256']), 'Invalid source citation')
    for key in ('evidence_types', 'controls'):
        strings(body[key], nonempty=key == 'evidence_types')
        require(all(x == x.strip() for x in body[key]), 'Untrimmed reference')
    patterns.validate(body['pattern'], body['parameters'])
    for field in ('target_requirement', 'covered_requirement'):
        require(body['parameters'].get(field) != body['id'], 'Self-reference')


@dataclass(frozen=True, init=False)
class Requirement:
    """Store only canonical JSON. Public objects are detached copies."""
    _json: str
    document_bytes: bytes

    def __init__(self, definition, document_bytes):
        body = deepcopy(definition)
        _validate(body)
        source = body['source']
        require(isinstance(document_bytes, bytes) and
                sha256(document_bytes).hexdigest() == source['sha256'], 'Source hash mismatch')
        require(source['quote'] in document_bytes.decode('utf-8'), 'Quotation absent from source')
        for key in ('controls', 'evidence_types'):
            body[key].sort()
        object.__setattr__(self, 'document_bytes', document_bytes)
        object.__setattr__(self, '_json', json.dumps(body, sort_keys=True, separators=(',', ':')))

    @property
    def body(self):
        return json.loads(self._json)

    @property
    def fingerprint(self):
        return sha256(self._json.encode()).hexdigest()

    def record(self):
        body = self.body
        return GRCRecord('requirement-' + self.fingerprint, 'requirement', 'governance_obligations',
                         body['statement'], body, version=body['revision'], status='draft')

    def workflow_key(self, subject_id):
        require(text(subject_id) and subject_id == subject_id.strip(), 'Subject ID required')
        b = self.body
        return digest([b['organization'], b['scope']['subject_type'], b['scope']['namespace'],
                       subject_id, b['id']])


def revision_changes(before, after):
    """Reject forks, skipped revisions and reassignment to another organization."""
    a, b = before.body, after.body
    require((a['organization'], a['id']) == (b['organization'], b['id']), 'Different obligation')
    require(b['revision'] == a['revision'] + 1 and b['previous'] == before.fingerprint,
            'Revision does not follow this snapshot')
    require(timestamp(b['effective_at']) > timestamp(a['effective_at']), 'Backdated revision')
    fields = [k for k in FIELDS if k not in ('revision', 'previous') and a[k] != b[k]]
    require(any(k != 'effective_at' for k in fields), 'No substantive revision')
    return fields


def review_applies(requirement, review, as_of):
    """Match an externally supplied governance decision. No authority is issued here."""
    exact(review, ('fingerprint', 'actor', 'cell', 'decision', 'at', 'reason'))
    _names(review, ('actor', 'reason'))
    require(review['decision'] in ('approved', 'rejected'), 'Invalid review decision')
    now = timestamp(as_of)
    return (review['cell'] == 'CELL-001' and review['decision'] == 'approved'
            and review['fingerprint'] == requirement.fingerprint
            and timestamp(review['at']) <= now and timestamp(requirement.body['effective_at']) <= now)


def effective_revision(history, as_of):
    """Select by effective date only. Review is a separate decision on this exact revision."""
    now = timestamp(as_of)
    require(isinstance(history, (list, tuple)) and history and history[0].body['revision'] == 1,
            'Supply a complete ordered revision history')
    for before, after in zip(history, history[1:]):
        revision_changes(before, after)
    return next((r for r in reversed(history) if timestamp(r.body['effective_at']) <= now), None)
