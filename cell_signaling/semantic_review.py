"""Independent per-candidate checks alongside the whole-section challenger."""
import re

from .assessment_contract import digest, exact, require, strings, text
from .local_ollama import obj, enum, array
from .semantic_grounding import ground_actor, ground_subject
from .semantic_rules import REQUIRED, SUPPORTING, validate

TEXT = dict(type='string', minLength=1)
REVIEW = obj(dict(verdict=enum(['agree','dispute','uncertain']), reason=TEXT,
                  blocking_findings=array(TEXT), warnings=array(TEXT),
                  observations=array(TEXT), questions=array(TEXT)))
GUIDANCE = (
    'Propose parameters and a routing cell. Explain assumptions in rationale. Use each mandatory evidence type once. Put optional context in supporting. '
    'Subject is the exact regulated object or population, null if absent. '
    'Actor is only the explicitly named performer or authorizing party without articles. '
    'Return JSON null for an unstated performer. Never substitute an object, required role, '
    'recipient or inferred cell. A requirement to have an owner does not name a performer. '
    'Use January 1 UTC for calendar windows and as_of for rolling. Monthly is one month, '
    'quarterly three months. A deadline starts at the triggering event. Inventory is the '
    'list being checked against the reference population. Use strings for decimals.')


def configure(shape, code):
    props = shape['properties']
    del props['dependencies']
    props.update(actor={'type':['string','null']}, subject={'type':['string','null']},
                 evidence_types=array(enum(REQUIRED[code])),
                 supporting=array(enum(SUPPORTING[code])) if SUPPORTING[code] else
                 dict(array(TEXT), maxItems=0))
    return obj(props)


def annotate(candidate, details):
    body = candidate['definition']
    actor = details['actor']
    subject = details['subject']
    quote = body['source']['quote']
    require(actor is None or text(actor), 'Invalid actor')
    require(subject is None or text(subject), 'Invalid subject')
    actor, status = ground_actor(body['pattern'], quote, actor)
    subject = ground_subject(body['pattern'], quote, subject)
    for key, value in [('subject', subject), ('actor', actor)]:
        if value != details[key]:
            candidate['original_' + key] = details[key]
    if actor is not None and actor == subject:
        status = 'ambiguous'
    candidate.update(actor=actor, obligation_actor=actor, actor_status=status, subject=subject,
                     required_role=body['parameters'].get('responsibility'),
                     proposed_responsible_cell=body['responsible_cell'], supporting=details['supporting'])
    candidate['semantic_fingerprint'] = digest(candidate)


def check(report, ask, safe):
    issues = report['validation_issues']
    for candidate in report['candidates']:
        b = candidate['definition']
        code = b['pattern']
        errors = validate(code, b['evidence_types'], candidate['supporting'],
                          candidate['suggested_dependencies'], candidate['actor'],
                          b['source']['quote'], b['parameters'])
        if code in ('P04', 'P08', 'P15') and not any(
                link['type'] == 'triggered_by' for link in candidate['suggested_dependencies']):
            errors.append('Verify the start event against the quoted trigger.')
        if code == 'P12' and not any(
                link['type'] == 'requires' for link in candidate['suggested_dependencies']):
            errors.append('Verify the prerequisite against the quoted ordering.')
        if candidate['actor_status'] == 'ambiguous':
            errors.append('Check actor against subject and citation.')
        subject = candidate['subject']
        if subject is None and 'original_subject' in candidate:
            errors.append('Subject requires an exact citation.')
        if code in ('P04', 'P15') and not re.search(
                r'\b(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[ -]+'
                r'(?:hour|day|month|year)s?\b', b['source']['quote'], re.I):
            errors.append('Deadline lacks an explicit source duration.')
        challenge = ask('review_candidate', safe + 'Check just this obligation against the source. '
                        'Routing cells are suggestions, not source claims. Check actor, evidence relevance, scope, dependency direction, units and '
                        'timing. Identify unsupported claims. Try to disprove the proposal. Only material errors belong in blocking_findings. Positive comments go in observations. Unspecified details go in questions.',
                        dict(source=report['source'], candidate=candidate,
                             mandatory=REQUIRED[code], optional=SUPPORTING[code]), REVIEW)
        exact(challenge, REVIEW['properties'])
        for field in ('blocking_findings', 'warnings', 'observations', 'questions'):
            strings(challenge[field])
        require(challenge['verdict'] in REVIEW['properties']['verdict']['enum']
                and text(challenge['reason']), 'Invalid candidate challenge')
        candidate.update(challenge=challenge, validation_issues=errors)
        issues.extend(f'{code}: {error}' for error in errors)
        if challenge['verdict'] != 'agree' or challenge['blocking_findings']:
            report['status'] = 'needs_follow_up'
    if issues:
        report['status'] = 'needs_follow_up'
    report['version'] = 'extraction-8'
    return report
