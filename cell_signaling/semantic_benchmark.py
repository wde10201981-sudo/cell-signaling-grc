"""Local benchmark. Expected answers enter scoring only."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from .assessment_contract import require, digest
from .local_ollama import LocalOllama
from .policy_extraction import ROOT, extract, extraction_request


def score(expected, candidates):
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
    for index, case in enumerate(cases, 1):
        print(f"{index}/{len(cases)} {case['id']}", flush=True)
        meta = dict(organization='DEMO', document='Synthetic benchmark', version='1',
                    section=case['id'], effective_at='2026-01-01T00:00:00Z',
                    scope=dict(namespace='demo', subject_type='case', population='synthetic'))
        result = dict(id=case['id'])
        model.calls.clear()
        try:
            report = extract(case['text'].encode(), meta, model._chat, semantic=True)
            result['report'] = report
            counts[report['status']] += 1
        except (ValueError, OSError, KeyError, TypeError) as exc:
            result['failure'] = str(exc)
            counts['failed'] += 1
        metric = score(case['expected'], result.get('report', {}).get('candidates', []))
        result['score'] = metric
        for field in ('expected','matched','proposed'):
            counts[field] += metric[field]
        counts['exact_cases'] += int(not metric['errors'])
        (folder / (case['id']+'.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')
    model.preflight()
    require(model.metadata['model_digest'] == pinned, 'Model changed. Diagnostic results only.')
    summary = dict(counts=counts, model=model.metadata, corpus_hash=digest(cases),
                   field_recall=counts['matched']/counts['expected'],
                   field_precision=counts['matched']/counts['proposed'] if counts['proposed'] else None,
                   exact_case_rate=counts['exact_cases']/len(cases))
    (folder/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True)
    parser.add_argument('--limit', type=int, choices=range(1,26), default=25)
    args = parser.parse_args()
    cases = json.loads((ROOT/'semantic_cases.json').read_text(encoding='utf-8'))
    folder = Path('local-output') / datetime.now(timezone.utc).strftime('benchmark-%Y%m%d-%H%M%S-%f')
    print(folder, flush=True)
    print(json.dumps(run(LocalOllama(transport=extraction_request), folder, cases[:args.limit]), indent=2))


if __name__ == '__main__':
    main()
