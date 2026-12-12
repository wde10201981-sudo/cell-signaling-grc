"""Poll an existing local fleet journal for due work. No approvals are issued."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time

from .fleet import Fleet
from .responsibility_assignment import timestamp


def _utc(when):
    return when.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _check_journal(path):
    # Avoid silently initializing a missing, empty, or Phase 1 database.
    if not path.is_file():
        raise ValueError('Expected an existing fleet database')
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        if not {'assets', 'fleet_entries', 'fleet_config'} <= {row[0] for row in tables}:
            raise ValueError('Expected a Phase 2 fleet database')
    finally:
        db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('--once', action='store_true', help='Process one monitoring pass')
    parser.add_argument('--at', type=timestamp, help='ISO time with offset for one pass (implies --once)')
    parser.add_argument('--interval', type=int, default=60, help='Seconds between passes (default 60)')
    args = parser.parse_args(argv)
    if args.interval < 1:
        parser.error('Interval must be at least one second')
    try:
        _check_journal(args.database)
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.error(str(exc))

    fleet = Fleet(args.database)
    try:
        while True:
            at = _utc(args.at or datetime.now(timezone.utc))
            result = fleet.tick(at)
            print(json.dumps({'at': at, 'result': result}, sort_keys=True), flush=True)
            if args.once or args.at:
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 130
    finally:
        fleet.close()


if __name__ == '__main__':
    raise SystemExit(main())
