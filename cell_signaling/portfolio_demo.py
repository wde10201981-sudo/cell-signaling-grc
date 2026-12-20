"""Stream ten independent synthetic obligations per asset into a new portfolio."""
import argparse
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
from time import perf_counter

from .policy_demo import AS_OF, cases
from .requirements import Requirement

CODES = ('P01', 'P02', 'P03', 'P04', 'P05', 'P06', 'P07', 'P08', 'P09', 'P13')


def rows(n):
    """Generate scoped evidence without supplying any evaluator conclusions."""
    if type(n) is not int or n < 1:
        raise ValueError('Expected a positive asset count')
    templates = []
    for req, template in cases():
        body = req.body
        code = body['pattern']
        if code in CODES:
            body['scope']['subject_type'] = 'information_asset'
            scoped = Requirement(body, body['source']['quote'].encode())
            templates.append((code, scoped, template))
    for i in range(n):
        subject = f'ASSET-{i:06d}'
        for code, req, template in templates:
            identity = f'{subject}/{code}'
            row = dict(template, id=identity + '/1', fingerprint=req.fingerprint,
                       workflow=req.workflow_key(subject), facts=deepcopy(template['facts']),
                       sources={name: f'fixture/{identity}/1' for name in template['sources']})
            evidence = [row]
            if code == 'P03':
                row['facts'].update(events=[], complete=True)
            elif code == 'P05':
                row['facts'].update(approved_at=None, complete=False)
            elif code == 'P07':
                row['facts'].update(expected=[subject], recorded=[subject])
            elif code == 'P09':
                evidence.append(dict(row, id=identity + '/2', facts=dict(row['facts'], value='99'),
                                     sources={'threshold': f'fixture/{identity}/2'}))
            yield req, subject, evidence


def main():
    from .portfolio import Portfolio

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=int, default=100)
    parser.add_argument('--database', type=Path, help='New SQLite file, otherwise in memory')
    args = parser.parse_args()
    if args.assets < 1:
        parser.error('Expected at least one asset')
    if args.database:
        args.database.parent.mkdir(parents=True, exist_ok=True)
        try:
            args.database.touch(exist_ok=False)
        except FileExistsError:
            parser.error('Choose a new database to preserve existing assessments')
    with closing(Portfolio(args.database or ':memory:')) as portfolio:
        start = perf_counter()
        portfolio.seed(rows(args.assets), AS_OF)
        elapsed = perf_counter() - start
        print(json.dumps(dict(assets=args.assets, requirements_per_asset=len(CODES),
                              expected_assessments=args.assets * len(CODES),
                              seed_seconds=round(elapsed, 4), summary=portfolio.summary()), indent=2))


if __name__ == '__main__':
    main()
