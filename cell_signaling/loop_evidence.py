"""Single-subject ownership assessments and the recovery evidence gate."""

from .assessment_contract import require
from .qualified_assignment import evaluate
from .responsibility_assignment import timestamp


def assess(rule, packet):
    """Return the full qualified assignment snapshot for one monitored subject."""
    result = evaluate(rule, packet)
    require(len(result['rows']) == 1, 'Monitor exactly one subject per loop')
    return result


def _evidence(result):
    packet = result['input_snapshot']['packet']
    yield from packet['assignments']
    yield from packet['eligibility_evidence']


def require_fresh(result, completed_at, previous_results):
    """Check recovery against earlier snapshots, excluding the candidate itself.

    The contract has no observation timestamp. Require both receipt and the
    start of validity after completion for every cited record. These assertions
    cannot authenticate the source or independently prove observation time.
    """
    cutoff = timestamp(completed_at)
    snapshot = result['input_snapshot']
    verified = assess(snapshot['rule'], snapshot['packet'])
    require(result == verified, 'Assessment differs from recomputed evidence')
    require(verified['full_coverage_supported'],
            'Recovery requires supported ownership and complete inventory')
    prior_ids = {e['id'] for prior in previous_results for e in _evidence(prior)}
    row = verified['rows'][0]
    cited = set(row['assignment_evidence_ids'])
    for party in row['party_results']:
        cited.update(party['evidence_ids'])
    for evidence in _evidence(verified):
        require(evidence['id'] not in prior_ids, 'Recovery packet reuses an evidence ID')
        if evidence['id'] in cited:
            require(timestamp(evidence['received_at']) > cutoff
                    and timestamp(evidence['valid_from']) > cutoff,
                    'Cited evidence must be received and become valid after completion')
