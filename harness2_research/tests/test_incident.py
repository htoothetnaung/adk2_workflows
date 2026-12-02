import json
from research.harness2_adk2.incident.agent import base_files, make_agent
from research.harness2_adk2.incident.grading import grade
from research.harness2_adk2.live.model import LunaLlm


def test_grade_checks_unknown_and_exact_schema():
    expected = {'id':'A','severity':'P1','affected_users':12,'mitigation':'Pause retries','root_cause':None,'next_step':'Escalate'}
    assert grade(json.dumps(expected), expected)['status'] == 'pass'
    assert grade(json.dumps(expected | {'root_cause':'billing bug'}), expected)['status'] == 'fail'
    assert grade(json.dumps(expected | {'extra':1}), expected)['status'] == 'fail'
    assert grade('not json', expected)['status'] == 'fail'


def test_factory_has_no_external_tools():
    agent = make_agent(base_files(), LunaLlm(lambda _: None))
    assert not agent.tools
    assert 'Do not assign severity' in agent.instruction

import pytest
from research.harness2_adk2.incident.__main__ import CASES, public_task
from research.harness2_adk2.pipeline import Pipeline

@pytest.mark.asyncio
async def test_incident_uses_official_driver_and_keeps_hidden_expected_separate(tmp_path):
    class Backend:
        model = 'mock'
        async def call(self, stage, payload):
            assert CASES[0][3] not in payload.values()
            assert 'expected.json' not in json.dumps(payload)
            if stage == 'execute':
                from research.harness2_adk2.common import digest
                return {'deliverable':'{}','trajectory':[], 'bundle_hash':digest(payload['harness'])}
            return {'text': 'NO_ENTRY' if payload['label'].startswith('experience.') else '<notes>No change.</notes>', 'edits':{}}
    task = public_task(CASES[0])
    result = await Pipeline(Backend(),base_files(),workers=1,k=1,library_enabled=False).run([task],tmp_path/'run')
    assert any(c['callable']=='harness2.core.schedule.run_task' for c in result['method_calls'])
    assert result['tasks'][0]['status'] == 'completed'
    selected = result['tasks'][0]['selected']
    assert selected['harness'] == base_files()
    assert selected['execution']['bundle_hash'] == selected['execution']['harness_hash']

@pytest.mark.asyncio
async def test_incident_executor_runs_adk_agent_without_network():
    from research.harness2_adk2.incident.__main__ import Executor
    from research.harness2_adk2.live.contracts import HarnessBundle
    class Transport:
        async def generate(self, request, scope, record_id):
            assert 'duplicate charge' in json.dumps(request).lower()
            return {'content': {'role': 'model', 'parts': [{'text': '{"id":"A"}'}]}}
    record = await Executor(Transport()).execute(public_task(CASES[0]), HarnessBundle(base_files()), 'id', 'scope')
    assert json.loads(record['deliverable']) == {'id':'A'}
    assert record['adk_events']
    assert record['bundle_hash'] == HarnessBundle(base_files()).hash


def test_official_session_wrapped_json_requires_complete_payload():
    from pydantic import ValidationError
    from research.harness2_adk2.live.backend import parse_session_result
    expected = {'text':'KEEP_BASE', 'edits':{}}
    assert parse_session_result({'text':json.dumps(expected)}) == expected
    assert parse_session_result(expected) == expected
    with pytest.raises(ValidationError):
        parse_session_result({'text':'{"text":"incomplete"}'})
