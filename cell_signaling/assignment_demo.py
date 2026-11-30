"""Run the deterministic assignment example; Ollama is not required."""
import argparse
import json
from pathlib import Path
from .responsibility_assignment import evaluate


def main():
    root = Path(__file__).resolve().parent.parent / 'examples'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rule', type=Path, default=root / 'account_responsibility_rule.json')
    parser.add_argument('--input', type=Path, default=root / 'account_responsibility_input.json')
    parser.add_argument('--output', type=Path, help='Write complete draft snapshot to a new file')
    args = parser.parse_args()
    try:
        rule = json.loads(args.rule.read_text(encoding='utf-8'))
        packet = json.loads(args.input.read_text(encoding='utf-8'))
        result = evaluate(rule, packet)
        if args.output:
            with args.output.open('x', encoding='utf-8') as f:
                json.dump(result, f, indent=2)
    except (ValueError, OSError) as exc:
        print('Processing failed; no coverage decision accepted:', exc)
        return 1
    print('DRAFT ASSIGNMENT TEST — structured evidence; source truth not verified')
    for row in result['rows']:
        print(f"{row['system_id']}/{row['account_id']}: {row['outcome']} — {row['reason']}")
    print('Counts:', result['counts'])
    print('Inventory complete:', result['inventory_complete'])
    print('Full coverage supported:', result['full_coverage_supported'])
    print('Expert review required. No delivery approval or risk priority assigned.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
