"""Pinned official-code loading and provenance; no method implementation here."""
from __future__ import annotations

import hashlib
import importlib
import inspect
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / 'UPSTREAM.json'


def provenance() -> dict:
    manifest = json.loads(MANIFEST.read_text())
    vendor = ROOT / manifest['vendored_root']
    for rel, expected in manifest['installed_sha256'].items():
        path = vendor / rel
        if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Official Harness2 source integrity failure: '+rel)
    package = vendor / 'harness2'
    loaded = sys.modules.get('harness2')
    if loaded is not None and Path(loaded.__file__).resolve() != package / '__init__.py':
        raise RuntimeError('Another harness2 package shadows the pinned official code')
    if str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))
    importlib.import_module('harness2')
    return {k:manifest[k] for k in ('repository','commit','license','patches')} | {
        'integrity_verified': True, 'source_root': str(package),
        'adapter_sha256': {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
            for name in ('pipeline.py','surface_text.py','common.py','live/backend.py',
                         'live/contracts.py','live/model.py','live/budget.py','live/sandbox.py',
                         'live/worker.py','live/study.py','live/scenarios.py')},
        'implementation': 'official Harness2 with documented operational-policy patch',
    }


PROVENANCE = provenance()


def origin(fn) -> dict:
    file = Path(inspect.getsourcefile(fn)).resolve()
    if not file.is_relative_to(Path(PROVENANCE['source_root'])):
        raise RuntimeError('Method callable is not from pinned official Harness2')
    return {'callable': fn.__module__+'.'+fn.__qualname__, 'file': str(file),
            'line': inspect.getsourcelines(fn)[1]}


if __name__ == '__main__':
    from harness2.core import schedule, recursion, selection, prompts
    from harness2.core.library import Library
    print(json.dumps(provenance() | {'entry_points':[origin(f) for f in (
        schedule.run_task, recursion.run_parallel, recursion.run_sequential,
        prompts.propose, prompts.aggregate, prompts.experience,
        selection.run_selection, selection.reflect_adoption, Library.add)]},indent=2))
