"""Independent per-candidate checks alongside the whole-section challenger."""
from .assessment_contract import digest, exact, require, strings, text
from .local_ollama import obj, enum, array
from .semantic_rules import REQUIRED, SUPPORTING, validate

TEXT = dict(type='string', minLength=1)
LINK = obj(dict(type=enum(['trigger','prerequisite','related']), target=TEXT, quote=TEXT))
REVIEW = obj(dict(verdict=enum(['agree','dispute','uncertain']), reason=TEXT, findings=array(TEXT)))
GUIDANCE = (
    ' Use every mandatory evidence type exactly once. Put optional context in supporting only. '
    'Actor is the exact source phrase for who must perform the duty, or null if unstated. '
    'Dependencies are typed links, each with a verbatim excerpt of the supplied quotation '
    'and target copied from that excerpt. Do not infer prerequisites from adjacent duties. '
    'Use an empty list if no link is explicit.')


def configure(shape, code):
    props = shape['properties']
    props.update(actor={'type':['string','null']}, dependencies=array(LINK),
                 evidence_types=array(enum(REQUIRED[code])),
                 supporting=array(enum(SUPPORTING[code])) if SUPPORTING[code] else
                 dict(array(TEXT), maxItems=0))
    return obj(props)


def annotate(candidate, details):
    candidate.update(actor=details['actor'], supporting=details['supporting'])
    candidate['semantic_fingerprint'] = digest(candidate)


def check(report, ask, safe):
    issues = report['validation_issues']
    for candidate in report['candidates']:
        b = candidate['definition']
        code = b['pattern']
        errors = validate(code, b['evidence_types'], candidate['supporting'],
                          candidate['suggested_dependencies'], candidate['actor'],
                          b['source']['quote'], b['parameters'])
        challenge = ask('review_candidate', safe + 'Check just this obligation against the source. '
                        'Check actor, evidence relevance, scope, dependency direction, units and '
                        'timing. Identify unsupported claims. Do not require unspecified details.',
                        dict(source=report['source'], candidate=candidate,
                             mandatory=REQUIRED[code], optional=SUPPORTING[code]), REVIEW)
        exact(challenge, REVIEW['properties'])
        strings(challenge['findings'])
        require(challenge['verdict'] in REVIEW['properties']['verdict']['enum']
                and text(challenge['reason']), 'Invalid candidate challenge')
        candidate.update(challenge=challenge, validation_issues=errors)
        issues.extend(f'{code}: {error}' for error in errors)
        if challenge['verdict'] != 'agree' or challenge['findings']:
            report['status'] = 'needs_follow_up'
    if issues:
        report['status'] = 'needs_follow_up'
    report['version'] = 'extraction-5'
    return report
