"""Export a self-contained, read-only browser inspector from actual offline runs."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .pipeline import Pipeline, ScriptedBackend


def encode_reports(reports: list[dict]) -> str:
    if not reports or any(not isinstance(r.get('tasks'), list) or not r['tasks'] for r in reports):
        raise ValueError('Inspector requires nonempty pipeline reports')
    # JSON goes into an inert script block: prevent a source string closing it.
    return json.dumps(reports, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')


def write_inspector(reports: list[dict], output: Path) -> None:
    template = Path(__file__).with_name('inspector.template.html').read_text()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace('__REPORTS__', encode_reports(reports)))


async def demo_reports() -> list[dict]:
    tasks = [
        {'id': 'mechanism', 'question': 'How does Propose–Probe–Compose improve a research harness?', 'scenario': 'helpful'},
        {'id': 'limitations', 'question': 'What happens when an edit encourages biased source selection?', 'scenario': 'harmful'},
        {'id': 'transfer', 'question': 'Should we adopt an edit when its behavioral effect is ambiguous?', 'scenario': 'ambiguous'},
    ]
    reports = []
    for k in (1, 2):
        for mode in ('parallel', 'sequential'):
            reports.append(await Pipeline(ScriptedBackend(),
                {'workflow': 'Read sources and write a sourced research report.'},
                mode=mode, k=k, workers=4).run(tasks))
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('inspector.html'))
    parser.add_argument('--run', type=Path, action='append', help='Existing run.json to inspect instead of demos')
    parser.add_argument('--study', type=Path, help='Tool-enabled v2 study.json, including comparison arms and audits')
    args = parser.parse_args()
    if args.study:
        from .live.visual import write_study_inspector
        write_study_inspector(json.loads(args.study.read_text()),args.output)
        print(args.output.resolve())
        return
    reports = [json.loads(p.read_text()) for p in args.run] if args.run else asyncio.run(demo_reports())
    write_inspector(reports, args.output)
    print(args.output.resolve())


if __name__ == '__main__':
    main()
