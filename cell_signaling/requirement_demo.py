"""Synthetic policy revisions. No assessment, approval or work is issued."""
from hashlib import sha256
import json

from . import policy_patterns
from .requirements import Requirement, VERSION, revision_changes, review_applies


def sample(months=12, previous=None):
    period = {12: 'year', 3: 'quarter'}[months]
    quote = f'All privileged accounts must be reviewed once per calendar {period}.'
    document = ('4.1 Access reviews\n' + quote).encode()
    version = previous.body['revision'] + 1 if previous else 1
    body = dict(schema=VERSION, catalog=policy_patterns.VERSION, organization='DEMO',
                id='PRIV-REVIEW', revision=version, previous=previous.fingerprint if previous else None,
                effective_at=f'{2025+version}-01-01T00:00:00Z',
                source=dict(document='Synthetic access policy', version=str(version), section='4.1',
                            quote=quote, sha256=sha256(document).hexdigest()),
                scope=dict(subject_type='account', namespace='IAM', population='privileged'),
                statement=quote, rationale='Calendar periods begin on January 1 UTC in this example.',
                responsible_cell='CELL-003', pattern='P03',
                parameters=dict(activity='access_review', minimum=1, window='calendar',
                                anchor='January 1 UTC', amount=months, unit='month'),
                evidence_types=['review_completion', 'account_inventory'], controls=['CTRL-001'])
    return Requirement(body, document), document


def main():
    annual, _ = sample()
    quarterly, _ = sample(3, annual)
    review = dict(fingerprint=annual.fingerprint, actor='Demo reviewer', cell='CELL-001',
                  decision='approved', at='2026-01-01T00:00:00Z', reason='Synthetic decision')
    print(json.dumps(dict(changed=revision_changes(annual, quarterly),
                          same_workflow=annual.workflow_key('A') == quarterly.workflow_key('A'),
                          old_review_applies=review_applies(quarterly, review, quarterly.body['effective_at']),
                          candidate=quarterly.body, fingerprint=quarterly.fingerprint), indent=2))


if __name__ == '__main__':
    main()
