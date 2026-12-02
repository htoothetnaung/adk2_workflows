"""Local CLI; the default backend is offline and makes no API calls."""
import argparse
import asyncio
import json
from pathlib import Path

from .pipeline import Pipeline, ScriptedBackend


def main():
    parser = argparse.ArgumentParser(description='Harness² research on the pinned ADK graph runtime')
    parser.add_argument('--mode', choices=['parallel', 'sequential'], default='parallel')
    parser.add_argument('--k', type=int, choices=range(1, 6), default=1)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--tasks', type=Path, help='JSON array of tasks and fixed source text')
    parser.add_argument('--model', help='Opt in to live ADK agent calls using this model')
    parser.add_argument('--max-stage-calls', type=int, default=100)
    args = parser.parse_args()
    tasks = json.loads(args.tasks.read_text()) if args.tasks else [
        {'id': 'mechanism', 'question': 'Explain the contrastive improvement step.', 'scenario': 'helpful'},
        {'id': 'limitations', 'question': 'Explain risks of using biased evidence.', 'scenario': 'harmful'},
        {'id': 'transfer', 'question': 'When should a lesson not be reused?', 'scenario': 'ambiguous'},
    ]
    if args.model:
        parser.error('Use research.harness2_adk2.live run for budgeted gpt-6-luna experiments; arbitrary-model execution is retired.')
    backend = ScriptedBackend()
    pipeline = Pipeline(backend, {'workflow': 'Read sources and write a sourced research report.'},
                        mode=args.mode, k=args.k, workers=args.workers)
    report = asyncio.run(pipeline.run(tasks, args.output_dir))
    summary = {'backend': report['backend'], 'mode': args.mode, 'k': args.k,
               'tasks': [{'id': t['id'], 'status': t['status'],
                          'prior_entries': t['library_snapshot_ids'],
                          'error': t.get('error')} for t in report['tasks']],
               'library_entries': len(report['library'])}
    print(json.dumps(summary, indent=2))
    return 0 if all(t['status'] == 'completed' for t in report['tasks']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
