"""Conservative English forms. Never consult metadata or the benchmark key."""
import re

from .semantic_language import actor_is_unstated

EXCEPTION = re.compile(
    r'Exceptions? to (?P<ref>[A-Z]+-\d+) (?:require|requires|need|needs) '
    r'authorization by (?:the )?(?P<authority>[\w -]+?) and '
    r'(?:an? )?(?:mandatory )?(?:expiration|expiry) date\.?', re.I)


def exception_terms(quote):
    match = EXCEPTION.fullmatch(quote.strip())
    if match and not re.search(r'\b(?:or|and|unless|except|without)\b', match['authority'], re.I):
        return dict(covered_requirement=match['ref'], authority=match['authority'], expiry_required=True)


def ground_actor(code, quote, proposed):
    verbs = {'P05': 'approve', 'P15': 'notify', 'P04': 'correct|restore|resolve',
             'P08': 'retain', 'P03': 'review|inspect'}
    if code in verbs:
        match = re.match(r'^(?:[Tt]he )?([\w-]+(?: [\w-]+){0,4}) (?:must|shall) (?:'
                         + verbs[code] + r')\b', quote)
        if match and not re.search(r'\b(and|or|if|when|unless|after|before|each|every|all)\b',
                                   match[1], re.I):
            return match[1], 'explicit'
    if code == 'P10' and exception_terms(quote):
        return exception_terms(quote)['authority'], 'explicit'
    if actor_is_unstated(code, quote) or (code == 'P07' and re.fullmatch(
            r'(?:The )?[\w -]+ (?:inventory|register|roster) (?:must|shall) '
            r'(?:include|contain) every [\w -]+ from the [\w -]+\.?', quote)
            and not re.search(r'\b(by|and|or)\b', quote, re.I)):
        return None, 'unstated'
    if proposed is None:
        return None, 'unstated'
    if not re.search(r'(?<!\w)' + re.escape(proposed) + r'(?!\w)', quote):
        return None, 'ambiguous'
    return proposed, 'explicit'


def ground_subject(code, quote, proposed):
    cues = {
        'P02': r'All assigned (.+?) (?:must|shall) ',
        'P04': r'[\w -]+ (?:must|shall) (?:restore|correct|resolve) (.+?) within ',
        'P06': r'(?:The )?(.+?) (?:must|shall) be (?:different|distinct) ',
        'P07': r'(?:The )?(.+? (?:inventory|register|roster)) (?:must|shall) ',
        'P09': r'(?:The )?(.+?) (?:must|shall) ',
        'P11': r'(.+?) is (?:prohibited|forbidden)',
        'P14': r'Requirement ([\w-]+) applies ',
    }
    if code in cues:
        match = re.match(cues[code], quote)
        if match and not re.search(r'[.;!?]', match[1]):
            return match[1]
    if code == 'P10' and exception_terms(quote):
        return exception_terms(quote)['covered_requirement']
    if proposed:
        term = proposed.replace('_', ' ') if proposed not in quote else proposed
        hits = re.findall(r'(?<!\w)' + re.escape(term) + r'(?!\w)', quote, re.I)
        if len(set(hits)) == 1:
            return hits[0]
    return None


def calendar_anchor_only(quote, items):
    """Require a shared citation and a single recurrence with no deadline."""
    if not any(isinstance(row, dict) and row.get('pattern') == 'P03'
               and row.get('quote') == quote for row in items):
        return False
    if re.search(r'\b(?:by|before|after|within|until|and|or|unless|except|due|deadline)\b',
                 quote, re.I):
        return False
    return bool(re.fullmatch(
        r'[\w -]+ (?:once|twice|\d+ times) per calendar (?:month|quarter|year) '
        r'(?:beginning|starting) January 1 UTC\.?', quote.strip(), re.I))
