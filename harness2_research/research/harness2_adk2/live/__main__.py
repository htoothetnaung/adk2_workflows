"""Explicit, fail-closed CLI. init/check/inspect never make model calls."""
import argparse
import asyncio
from datetime import date
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from .budget import Ledger
from .model import PRICING_VERIFIED,PRICING_SOURCE
from .sandbox import IMAGE,preflight,BUILD_SOURCES,source_digest
from .scenarios import generate_dataset
from .study import LEDGER_PATH,run_study
from .visual import write_study_inspector,fixture_preview


def build_image():
    repo = Path(__file__).resolve().parents[3]
    paths = BUILD_SOURCES
    # Send only allowlisted source, never config/.env, datasets or audit labels.
    with tempfile.TemporaryDirectory(prefix='h2-image-') as directory:
        context=Path(directory)
        for name in paths:
            target=context/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(repo/name,target)
        shutil.copyfile(Path(__file__).with_name('Dockerfile'),context/'Dockerfile')
        return subprocess.run(['docker','build','--label','org.atenxion.harness2.source='+source_digest(),'-t',IMAGE,str(context)]).returncode


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('init','run','inspect'):
        child=sub.add_parser(cmd);child.add_argument('--workspace',type=Path,required=True)
        if cmd=='run':
            child.add_argument('--cases',type=int,choices=range(1,13),default=3)
            child.add_argument('--seed',type=int,choices=[42,7,19],default=42)
            child.add_argument('--through',choices=['one_step','parallel_k2','sequential_k2'],default='sequential_k2')
    sub.add_parser('check');sub.add_parser('build-image')
    a=p.parse_args()
    if a.command=='init':
        generate_dataset(a.workspace/'dataset')
        write_study_inspector(fixture_preview(a.workspace),a.workspace/'inspector.html')
        print(json.dumps({'workspace':str(a.workspace.resolve()),'inspector':str((a.workspace/'inspector.html').resolve()),
                          'status':'fixtures_ready_no_model_calls'}));return 0
    if a.command=='inspect':
        for path in sorted((a.workspace/'runs').glob('*/study.json')):
            write_study_inspector(json.loads(path.read_text()),path.with_name('inspector.html'))
        return 0
    if a.command=='build-image':
        return build_image()
    checks=preflight()
    checks['pricing_verified']=PRICING_VERIFIED
    checks['pricing_source']=PRICING_SOURCE
    checks['pricing_fresh']=0 <= (date.today()-date.fromisoformat(PRICING_VERIFIED)).days <= 7
    checks['shared_ledger']=str(LEDGER_PATH)
    if LEDGER_PATH.exists():
        checks['budget']=Ledger(LEDGER_PATH).summary()
    checks['ready']=all(checks[k] for k in ['adk_ok','key_available','docker_ready','image_ready','pricing_fresh'])
    if a.command=='check' or not checks['ready']:
        print(json.dumps(checks,indent=2));return 0 if checks['ready'] else 2
    report=asyncio.run(run_study(a.workspace.resolve(),cases=a.cases,seed=a.seed,through=a.through,preflight_info=checks))
    print(json.dumps(report,indent=2));return 0 if report['status']=='finished' and not report['failed_cells'] else 2


if __name__=='__main__':
    raise SystemExit(main())
