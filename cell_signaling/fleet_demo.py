"""Measure and exercise the synthetic six-cell ownership lifecycle."""
import argparse
from contextlib import closing
import json
from pathlib import Path
from time import perf_counter

from .fleet import Fleet, ROLES
from .fleet_data import SHARED_PARTY, repair
from .loop_example import at


def exercise(fleet):
    start = perf_counter()
    affected = fleet.terminate(SHARED_PARTY, 1, at(2))
    elapsed = perf_counter() - start
    fleet.tick(at(2))
    impact = fleet.summary()
    fleet.tick(at(10))
    cases = fleet.db.execute("SELECT subject FROM assets WHERE status='open' ORDER BY subject").fetchall()
    for (asset,) in cases:
        fleet.report(asset, at(11), ROLES['owner'], 'Reconciled replacement owner with directory')
        fleet.observe(repair(fleet.packet(asset), at(12)), ROLES['reviewer'])
        fleet.approve(asset, at(13), ROLES['approver'], 'Reviewed fresh assignment and eligibility')
        current = fleet.packet(asset)
        current['evaluation_time'] = at(14)
        fleet.observe(current, ROLES['reviewer'])
    fleet.tick(at(14))
    return dict(affected=dict(affected), impact=impact, recovered=len(cases), final=fleet.summary(),
                impact_seconds=round(elapsed, 4))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=int, default=1000)
    parser.add_argument('--database', type=Path, help='New database, otherwise transient')
    args = parser.parse_args()
    if args.assets < 1:
        parser.error('Choose at least one asset')
    if args.database:
        args.database.parent.mkdir(parents=True, exist_ok=True)
        try:
            args.database.touch(exist_ok=False)
        except FileExistsError:
            parser.error('Choose a new database to preserve the previous run')
    with closing(Fleet(args.database or ':memory:')) as fleet:
        start = perf_counter()
        fleet.seed(args.assets)
        print(json.dumps(dict(assets=args.assets, seed_seconds=round(perf_counter()-start, 4),
                              **exercise(fleet)), indent=2))


if __name__ == '__main__':
    main()
