"""Exercise ownership recovery with synthetic evidence, local signals and SQLite."""
import argparse
from pathlib import Path

from .homeostasis import OwnershipLoop
from .loop_example import at, packet, rule

ROLES = dict(owner='Operations', reviewer='Assurance', approver='Governance')


def run(path=':memory:'):
    loop = OwnershipLoop(path, rule(), ROLES)
    try:
        if loop.history():
            raise ValueError('Demo requires an empty journal')
        loop.observe(packet(1), 'Assurance')
        loop.observe(packet(2, 'gap'), 'Assurance')
        loop.escalate(at(10), 'Assurance')
        loop.report(at(11), 'Operations', 'Updated owner register')
        loop.observe(packet(12, 'not_established'), 'Assurance')
        loop.report(at(13), 'Operations', 'Reconciled owner and business-line records')
        loop.observe(packet(14), 'Assurance')
        loop.close_case(at(15), 'Governance', 'Reviewed assignment and eligibility evidence')
        loop.observe(packet(16), 'Assurance')
        return loop.history()
    finally:
        loop.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, help='Optional new SQLite file')
    args = parser.parse_args()
    if args.database:
        args.database.parent.mkdir(parents=True, exist_ok=True)
        try:
            args.database.touch(exist_ok=False)
        except FileExistsError:
            parser.error('Choose a new file to preserve previous runs')
    print('Synthetic ownership case | local review only')
    for e in run(args.database or ':memory:'):
        state = e['state']
        outcome = e['assessment']['rows'][0]['whole_requirement'] if e['assessment'] else '-'
        signals = ', '.join(s['signal_type'] for s in e['signals'])
        print(f"{state['at'][:10]}  {state['status']:11} {outcome:16} {signals}")


if __name__ == '__main__':
    main()
