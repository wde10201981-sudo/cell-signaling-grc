"""Show one synthetic evidence bundle per policy pattern."""
from hashlib import sha256
import json
from pathlib import Path

from . import policy_conditions, policy_roles, policy_time
from .policy_evaluation import evaluate
from .policy_patterns import PATTERNS
from .requirement_demo import sample
from .requirements import Requirement

AS_OF = '2027-01-01T00:00:00Z'


def cases():
    params = json.loads((Path(__file__).resolve().parents[1] / 'examples' /
                         'pattern_parameters.json').read_text(encoding='utf-8'))
    facts = policy_conditions.examples() | policy_roles.examples() | policy_time.examples()
    for code, (name, _) in PATTERNS.items():
        quote = f'Synthetic {name} rule with parameters {json.dumps(params[code], sort_keys=True)}'
        doc = quote.encode()
        body = dict(sample()[0].body, id='DEMO-' + code, pattern=code, parameters=params[code],
                    source=dict(document='Examples', version='1', section=code, quote=quote,
                                sha256=sha256(doc).hexdigest()),
                    statement=quote, rationale='Demonstrate one structured assessment.',
                    scope=dict(subject_type='case', namespace='demo', population='synthetic'),
                    controls=[], evidence_types=[name])
        req = Requirement(body, doc)
        row = dict(id='e1', workflow=req.workflow_key('A'), fingerprint=req.fingerprint,
                   reviewed=True, authoritative=True, withdrawn=False, received_at=AS_OF,
                   valid_from=AS_OF, valid_until='2027-02-01T00:00:00Z',
                   sources={name:'fixture/' + code}, facts=facts[code])
        yield req, row


if __name__ == '__main__':
    for req, row in cases():
        result = evaluate(req, 'A', [row], AS_OF)
        print(result['pattern'], result['outcome'], result['findings'][0]['reason'])
