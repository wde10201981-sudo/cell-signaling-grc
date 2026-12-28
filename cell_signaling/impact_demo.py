"""Annual to quarterly access review change with an unrelated obligation."""
from contextlib import closing
import json

from .policy_impact import Impact
from .portfolio import Portfolio
from .requirement_demo import sample
from .requirements import Requirement


def demo(portfolio):
    annual, doc = sample()
    quarterly, _ = sample(3, annual)
    sibling = Requirement(dict(annual.body, id='OTHER-REVIEW', controls=['CTRL-002']), doc)
    at = '2027-01-01T00:00:00Z'
    def row(req, subject):
        proof = dict(id='proof-'+subject, workflow=req.workflow_key(subject),
                     fingerprint=req.fingerprint, reviewed=True, authoritative=True,
                     withdrawn=False, received_at=at, valid_from=at, valid_until='2028-01-01T00:00:00Z',
                     sources={'account_inventory':'accounts', 'review_completion':'log-'+subject},
                     facts=dict(activity='access_review', events=['2026-05-01T12:00:00Z'], complete=True))
        return req, subject, [proof]
    portfolio.seed([row(annual, 'A'), row(annual, 'B'), row(sibling, 'A')], at)
    impact = Impact(portfolio)
    chain = [('regulation','REG'), ('policy','POL'), ('requirement','PRIV-REVIEW'),
             ('standard','STD'), ('procedure','PROC'), ('control','CTRL-001'),
             ('execution','RUN'), ('evidence','LOG'), ('risk','RISK'), ('action','TASK')]
    for a,b in zip(chain, chain[1:]):
        impact.link('DEMO', a, b)
    return impact.revision(annual, quarterly)


if __name__ == '__main__':
    with closing(Portfolio(':memory:')) as portfolio:
        print(json.dumps(demo(portfolio), indent=2))
