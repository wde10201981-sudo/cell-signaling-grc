"""Narrow source cues for draft proposals. Never modify the quoted source."""
import re


def source_term(code, quote, values):
    """Limit repairs to a single terminal event with an unambiguous cue."""
    fields = {'P12': 'prerequisite', 'P04': 'start_event', 'P15': 'trigger'}
    field = fields[code]
    cue = (r'only after' if code == 'P12' else
           r'within \d+ (?:hour|day|month|year)s? (?:of|after|from|following)')
    if (len(re.findall(r'\b' + cue + r'\b', quote, re.I)) != 1
            or re.search(r'[;!?]|\.\s+\w|\b(?:and|if|when|not|before|until)\b', quote, re.I)):
        return
    match = re.search(r'\b' + cue + r' ([\w-]+(?: [\w-]+){0,5})\.?$', quote.strip(), re.I)
    if not match:
        return
    term = match[1]
    original = values[field].casefold()
    literal = term.casefold()
    if original == literal or (code != 'P12' and (
            original.endswith(' ' + literal) or original.startswith(literal + ' of '))):
        if literal != values.get('end_event', '').casefold():
            values[field] = term


def normalize(code, quote, params):
    values = dict(params)
    if re.search(r'\b(?:unless|except|or|instead|not monthly|not quarterly)\b', quote, re.I):
        return values
    if code in ('P04', 'P12', 'P15'):
        source_term(code, quote, values)
    elif code == 'P03':
        cues = []
        for match in re.finditer(r'\brolling\s+(\d+)[ -](hour|day|month|year)s?\b', quote, re.I):
            cues.append(('rolling', 'as_of', int(match[1]), match[2].lower()))
        for match in re.finditer(r'\b(calendar month|calendar quarter|monthly|quarterly)\b', quote, re.I):
            cues.append(('calendar', 'January 1 UTC', 3 if 'quarter' in match[1].lower() else 1, 'month'))
        if len(cues) == 1:
            values.update(zip(('window', 'anchor', 'amount', 'unit'), cues[0]))
    elif code == 'P09':
        operators = {'must not exceed':'le', 'shall not exceed':'le', 'at most':'le',
                     'at least':'ge', 'strictly below':'lt', 'strictly above':'gt'}
        matches = re.findall(r'\b(' + '|'.join(operators) + r')\s+(-?\d+(?:\.\d+)?)\s+(percent)\b',
                             quote.lower())
        if len(matches) == 1:
            op, number, unit = matches[0]
            values.update(operator=operators[op], value=number, unit=unit)
    elif code == 'P10':
        ids = re.findall(r'\b[Ee]xceptions? to ([A-Z]+-\d+)\b', quote)
        if len(ids) == 1:
            values['covered_requirement'] = ids[0]
    return values


def relationships(code, quote, params):
    """A duty points to a cited target. Omit links without a supported cue."""
    rules = {
        'P04': ('triggered_by', 'start_event', r'(?:of|after|following|from)'),
        'P08': ('triggered_by', 'start_event', r'(?:after|from|following)'),
        'P15': ('triggered_by', 'trigger', r'(?:of|after|following|upon)'),
        'P12': ('requires', 'prerequisite', r'(?:requires?|after|following|depends on)'),
        'P10': ('applies_to', 'covered_requirement', r'exceptions? to'),
        'P14': ('applies_to', 'target_requirement', r'requirement'),
    }
    links = []
    if code in rules:
        kind, key, cue = rules[code]
        target = params[key]
        if target in quote and re.search(r'\b' + cue + r'\s+(?:a |an |the )?' +
                                         re.escape(target) + r'(?!\w)', quote, re.I):
            links.append(dict(type=kind, target=target, quote=quote))
    if code == 'P05' and params['timing'] == 'before':
        match = re.search(r'\bbefore\s+([^.,;]+)', quote, re.I)
        if match and re.search(r'\bapprov(?:e|al)\b', quote[:match.start()], re.I):
            links.append(dict(type='precedes', target=match[1].strip(), quote=quote))
    for kind, cue in [('implemented_by', 'implemented by'), ('supported_by', 'supported by'),
                      ('accountable_to', 'accountable to'), ('related_to', 'related to')]:
        match = re.search(r'\b' + cue + r'\s+([A-Z]+-\d+)\b', quote)
        if match:
            links.append(dict(type=kind, target=match[1], quote=quote))
    return links


def actor_is_unstated(code, quote):
    """Conservative passive/object constructions with no separate agent clause."""
    if re.search(r'\b(by|from|and must|and shall|who|responsible for)\b|[;.!?]\s+\w', quote, re.I):
        return False
    cues = {
        'P01': r'\b(?:plan|profile|escalation|incident|account|accounts|queue|alert|asset|record|system)s? (?:must|shall) have (?:at least|exactly) one\b',
        'P02': r'\bassigned .+ (?:must|shall) (?:meet|satisfy)\b',
        'P06': r'\b(?:must|shall) be (?:different|distinct)\b',
        'P07': r'\b(?:inventory|register|roster) (?:must|shall) (?:include|contain)\b',
        'P09': r'\b(?:rate|rates|capacity|defects|ratio|percentage) (?:must|shall) (?:be|not exceed)\b',
        'P11': r'\bis (?:prohibited|forbidden)\b',
        'P13': r'\b(?:must|shall) be classified as\b',
        'P14': r'\bapplies (?:only )?when\b',
    }
    return code in cues and bool(re.search(cues[code], quote, re.I))
