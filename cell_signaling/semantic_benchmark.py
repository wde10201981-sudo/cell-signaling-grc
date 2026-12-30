"""Local benchmark. Expected answers enter scoring only."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from uuid import uuid4
from urllib.error import HTTPError

from .assessment_contract import require, digest
from .local_ollama import LocalOllama
from .policy_extraction import ROOT, extract, extraction_request


CORPORA = {
    'regression': ('cases', 'a66e6eb81071daff7a1e0b7b2c8eb21d0ad38bdfc5451f7d82f311346a17c38e'),
    'development': ('development', 'b4fcb25619387cefc6df5714338a2a91a8ab40cb3bfe8d5ff9400bf9703b8f19'),
    'holdout': ('holdout', 'e1a196940d47f4a61aba862d9f228412c3d6dfaa20aca97081bd27908941effb'),
}


def load_cases(suite):
    name, checksum = CORPORA[suite]
    rows = json.loads((ROOT/f'semantic_{name}.json').read_text(encoding='utf-8'))
    require(digest(rows) == checksum, 'Benchmark corpus changed')
    return rows


def audited_chat(model, history, pinned, partial=None):
    """Only replay a reset or HTTP 500 during local inference, at most twice per logical call."""
    def ask(role, instructions, data, shape):
        call_id = uuid4().hex
        for attempt in (1, 2, 3):
            entry = dict(call_id=call_id, attempt=attempt, role=role, model_digest=pinned,
                         status='failed')
            history.append(entry)
            try:
                if not getattr(model, 'ready', True):
                    model.preflight()
                require(model.metadata['model_digest'] == pinned, 'Model changed during run')
                answer = model._chat(role, instructions, data, shape)
            except (ValueError, OSError) as exc:
                cause = exc
                while cause is not None:
                    if isinstance(cause, ConnectionResetError):
                        entry['status'] = 'reset'
                        break
                    if isinstance(cause, HTTPError) and cause.code == 500:
                        entry['status'] = 'http_500'
                        break
                    cause = cause.__cause__
                if cause is None:
                    raise
                if attempt == 3:
                    raise
                time.sleep(0.5 * attempt)
                model.preflight()
                require(model.metadata['model_digest'] == pinned, 'Model changed during retry')
            else:
                entry['status'] = 'ok'
                if partial is not None:
                    from copy import deepcopy
                    partial.append(dict(role=role, output=deepcopy(answer)))
                return answer
    return ask


def score(expected, candidates, *, components=None):
    remaining = list(candidates)
    errors = []
    matched = 0
    for target in expected:
        code = target['pattern']
        options = [c for c in remaining if c['definition']['pattern'] == code]
        if not options:
            errors.append([code, 'missing'])
            continue
        def differences(c):
            actual = c['definition']['parameters']
            fields = [k for k,v in target['parameters'].items() if actual.get(k) != v]
            if c['actor'] != target['actor']:
                fields.append('actor')
            return fields
        best = min(options, key=lambda c: len(differences(c)))
        remaining.remove(best)
        mismatch = differences(best)
        if components is not None:
            components['pattern_pairs'] += 1
            components['parameters_correct'] += int(not set(mismatch) - {'actor'})
            group = 'unstated' if target['actor'] is None else 'explicit'
            components[group + '_paired'] += 1
            components[group + '_correct'] += int('actor' not in mismatch)
        if mismatch:
            errors.append([code, *mismatch])
        else:
            matched += 1
    errors.extend([c['definition']['pattern'], 'extra'] for c in remaining)
    return dict(expected=len(expected), proposed=len(candidates), matched=matched, errors=errors)


def run(model, folder, cases):
    model.preflight()
    pinned = model.metadata['model_digest']
    folder.mkdir(parents=True, exist_ok=False)
    counts = Counter()
    components = Counter()
    run_id = uuid4().hex
    for index, case in enumerate(cases, 1):
        print(f"{index}/{len(cases)} {case['id']}", flush=True)
        meta = dict(organization='DEMO', document='Synthetic benchmark', version='1',
                    section=case['id'], effective_at='2026-01-01T00:00:00Z',
                    scope=dict(namespace='demo', subject_type='case', population='synthetic'))
        result = dict(id=case['id'], run_id=run_id, attempts=[])
        partial = []
        model.calls.clear()
        try:
            report = extract(case['text'].encode(), meta, audited_chat(model, result['attempts'], pinned, partial), semantic=True)
            counts['cases_with_validation_issues'] += int(bool(report['validation_issues']))
            counts['candidate_blocks'] += sum(
                c['challenge']['verdict'] != 'agree' or bool(c['challenge']['blocking_findings'])
                for c in report['candidates'])
            result['report'] = report
            counts[report['status']] += 1
        except (ValueError, OSError, KeyError, TypeError) as exc:
            result['failure'] = str(exc)
            result['diagnostics'] = dict(unverified_outputs=partial, delivery_ready=False)
            counts['failed'] += 1
        counts['http_500'] += sum(a['status'] == 'http_500' for a in result['attempts'])
        counts['resets'] += sum(a['status'] == 'reset' for a in result['attempts'])
        counts['retries'] += sum(a['attempt'] > 1 for a in result['attempts'])
        metric = score(case['expected'], result.get('report', {}).get('candidates', []), components=components)
        result['score'] = metric
        for field in ('expected','matched','proposed'):
            counts[field] += metric[field]
        counts['exact_cases'] += int(not metric['errors'])
        (folder / (case['id']+'.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')
    model.preflight()
    require(model.metadata['model_digest'] == pinned, 'Model changed. Diagnostic results only.')
    summary = dict(run_id=run_id, components=components, counts=counts, model=model.metadata, corpus_hash=digest(cases),
                   field_recall=counts['matched']/counts['expected'],
                   field_precision=counts['matched']/counts['proposed'] if counts['proposed'] else None,
                   exact_case_rate=counts['exact_cases']/len(cases))
    (folder/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.add_argument('--suite', choices=CORPORA, default='regression')
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    cases = load_cases(args.suite)
    if args.limit is not None and not 1 <= args.limit <= len(cases):
        parser.error('Limit outside selected corpus')
    folder = Path('local-output') / datetime.now(timezone.utc).strftime('benchmark-%Y%m%d-%H%M%S-%f')
    print(folder, flush=True)
    print(json.dumps(run(LocalOllama(transport=extraction_request), folder, cases[:args.limit]), indent=2))


if __name__ == '__main__':
    main()
