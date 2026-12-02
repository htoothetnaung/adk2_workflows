"""Self-contained extension of the research inspector; no network or model calls."""
import json
from pathlib import Path

from .contracts import base_bundle
from ..upstream import PROVENANCE
from .scenarios import Environments
from .sandbox import CATALOG


def fixture_preview(workspace: Path) -> dict:
    manifest=json.loads((workspace/'dataset/manifest.json').read_text())
    envs=Environments(workspace/'dataset')
    tasks=[]
    for task in manifest['tasks']:
        view={**task,'tool_catalog':CATALOG[task['domain']]}
        if task['domain']=='documents':
            rid=envs.reset(task)
            docs=envs.call(rid,'list_documents',{})['documents']
            view['fixture_inputs']={'documents':[envs.call(rid,'read_document',{'document_id':d}) for d in docs],
                                    'purchase_orders':envs.call(rid,'lookup_purchase_orders',{})}
        tasks.append(view)
    return {'schema_version':2,'label':'Fixture preview · no model experiment has run', 'status':'not_run',
            'method':PROVENANCE, 'model':'gpt-6-luna','adk_version':'2.14.0','planned':[],'reports':[], 'preview_tasks':tasks,
            'base_bundles':{d:base_bundle(d).files for d in ('documents','support')},
            'budget':{'accounted_upper_usd':0,'standard_estimate_usd':0,'absolute_limit_usd':3,'calls':0}}


def write_study_inspector(study: dict, output: Path):
    if study.get('schema_version')!=2 or not isinstance(study.get('reports'),list):
        raise ValueError('Expected a v2 study.json')
    data=json.dumps(study,ensure_ascii=False).replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(Path(__file__).with_name('inspector.template.html').read_text().replace('__STUDY__',data))
