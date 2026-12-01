"""Run a synthetic, composed assignment-and-eligibility test without Ollama."""
import argparse
import json
from pathlib import Path
from .qualified_assignment import evaluate


def main():
    root = Path(__file__).resolve().parent.parent / 'examples'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rule', type=Path, default=root / 'qualified_assignment_rule.json')
    parser.add_argument('--input', type=Path, default=root / 'qualified_assignment_input.json')
    parser.add_argument('--output', type=Path, help='Optional new file for the full draft snapshot')
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.rule.read_text(encoding='utf-8')),
                          json.loads(args.input.read_text(encoding='utf-8')))
        if args.output:
            with args.output.open('x', encoding='utf-8') as f:
                json.dump(result, f, indent=2)
    except (ValueError, OSError) as exc:
        print('Processing failed; no coverage decision accepted:', exc)
        return 1
    print('DRAFT QUALIFIED ASSIGNMENT — reviewed structured evidence; no AI calls')
    for row in result['rows']:
        print(f"{row['subject_id']}: assignment={row['assignment']}; eligibility={row['eligibility']}; whole requirement={row['whole_requirement']}")
    print('Counts:', result['counts'])
    print('Inventory complete:', result['inventory_complete'])
    print('Full coverage supported:', result['full_coverage_supported'])
    print('Draft interpretation; expert review required. No delivery approval.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
