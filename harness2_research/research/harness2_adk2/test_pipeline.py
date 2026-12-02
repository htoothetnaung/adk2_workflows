"""Historical custom-controller regression suite; active method tests are test_official.py."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research.harness2_adk2.legacy_pipeline import AdkGraph, Pipeline, ScriptedBackend, digest
from research.harness2_adk2.legacy_agent_backend import AdkAgentBackend

BASE = {'workflow': 'Read sources and finish a report.'}
TASK = {'id': 'one', 'question': 'Explain Harness²', 'sources': [{'id': 'paper', 'text': 'Fixed corpus'}]}


class Recorder(ScriptedBackend):
    def __init__(self):
        self.calls = []

    async def call(self, stage, payload):
        self.calls.append((stage, payload))
        return await super().call(stage, payload)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_both_modes_all_budgets_counts_and_ancestry(self):
        for mode in ('parallel', 'sequential'):
            for k in range(1, 6):
                with self.subTest(mode=mode, k=k):
                    backend = Recorder()
                    report = await Pipeline(backend, BASE, mode=mode, k=k).run([TASK])
                    task = report['tasks'][0]
                    self.assertEqual(task['status'], 'completed', task.get('error'))
                    stages = [s for s, _ in backend.calls]
                    self.assertEqual(stages.count('execute'), 4 * k)
                    self.assertEqual(stages.count('propose'), 2 * k)
                    self.assertEqual(stages.count('compose'), k)
                    self.assertEqual(stages.count('select'), int(k > 1))
                    self.assertEqual(stages.count('reflect'), 1)
                    self.assertTrue(report['adk_events'])
                    if mode == 'parallel':
                        self.assertEqual(len(task['steps']), 1)
                        self.assertTrue(all(c['candidate']['parent_hash'] == digest(BASE)
                                            for c in task['steps'][0]['candidates']))
                    else:
                        self.assertEqual(len(task['steps']), k)
                        for before, after in zip(task['steps'], task['steps'][1:]):
                            final = before['compositions'][0]
                            self.assertEqual(after['parent_hash'], digest(final['harness']))
                            self.assertIn(final['execution']['id'], after['prior_evidence_ids'])

    async def test_library_snapshot_h0_reset_and_no_entry(self):
        backend = Recorder()
        tasks = [dict(TASK, id='first'), dict(TASK, id='second', scenario='harmful'),
                 dict(TASK, id='third', scenario='ambiguous')]
        report = await Pipeline(backend, BASE).run(tasks)
        self.assertEqual([t['status'] for t in report['tasks']], ['completed'] * 3)
        self.assertEqual([t['library_snapshot_ids'] for t in report['tasks']],
                         [[], ['entry_first'], ['entry_first', 'entry_second']])
        self.assertEqual(len(report['library']), 2)
        for task in report['tasks']:
            self.assertEqual(task['references'][0]['harness_hash'], digest(BASE))
            stages = [e['stage'] for e in task['trace']]
            self.assertLess(stages.index('deliver'), stages.index('reflect'))
        self.assertEqual(report['tasks'][2]['selected']['harness'], BASE)
        self.assertNotEqual(report['tasks'][1]['selected']['harness'].get('sources'), 'skip dissent')
        for task_id in ('first', 'second', 'third'):
            snapshots = [digest(p['library']) for s, p in backend.calls
                         if p['task']['id'] == task_id and 'library' in p]
            self.assertEqual(len(set(snapshots)), 1)
        self.assertTrue(all('library' not in p and 'base' not in p
                            for s, p in backend.calls if s in ('execute', 'select')))

    async def test_sources_and_task_match_across_every_executor_run(self):
        recorder = Recorder()
        report = await Pipeline(recorder, BASE, k=2).run([TASK])
        self.assertEqual(report['tasks'][0]['status'], 'completed')
        executions = [p for s, p in recorder.calls if s == 'execute']
        self.assertEqual(len({digest(p['task']) for p in executions}), 1)

    async def test_failure_prevents_adoption_and_next_task_is_isolated(self):
        class Broken(Recorder):
            async def call(self, stage, p):
                if p['task']['id'] == 'broken' and stage == 'execute' and p['record_id'].startswith('probe'):
                    raise RuntimeError('Injected probe failure')
                return await super().call(stage, p)
        backend = Broken()
        report = await Pipeline(backend, BASE).run([dict(TASK, id='broken'), dict(TASK, id='next')])
        self.assertEqual(report['tasks'][0]['status'], 'failed')
        self.assertEqual(report['tasks'][0]['library_after_ids'], [])
        self.assertEqual(report['tasks'][1]['library_snapshot_ids'], [])
        self.assertEqual(report['tasks'][1]['status'], 'completed')
        self.assertFalse(any(s == 'reflect' and p['task']['id'] == 'broken' for s, p in backend.calls))

    async def test_bad_selection_and_fabricated_evidence_rejected(self):
        for broken_stage in ('select', 'compose', 'reflect'):
            class Bad(ScriptedBackend):
                async def call(self, stage, p):
                    reply = await super().call(stage, p)
                    if stage == broken_stage:
                        if stage == 'select':
                            reply['selected_id'] = 'nonexistent'
                        else:
                            reply['evidence_ids'] = ['nonexistent']
                    return reply
            report = await Pipeline(Bad(), BASE, k=2).run([TASK])
            self.assertEqual(report['tasks'][0]['status'], 'failed')
            self.assertEqual(report['library'], [])

    async def test_reflection_boolean_is_strict(self):
        class Invalid(ScriptedBackend):
            async def call(self, stage, payload):
                reply = await super().call(stage, payload)
                if stage == 'reflect':
                    reply['add_entry'] = 'false'
                return reply
        report = await Pipeline(Invalid(), BASE).run([TASK])
        self.assertEqual(report['tasks'][0]['status'], 'failed')
        self.assertEqual(report['library'], [])

    async def test_domain_library_isolation(self):
        report = await Pipeline(ScriptedBackend(), BASE).run([
            dict(TASK, id='a', domain='harness2'), dict(TASK, id='b', domain='other')])
        self.assertEqual(report['tasks'][1]['library_snapshot_ids'], [])

    async def test_output_persistence_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as parent:
            output = Path(parent) / 'run'
            report = await Pipeline(ScriptedBackend(), BASE).run([TASK], output)
            self.assertEqual(json.loads((output / 'run.json').read_text()), report)
            with self.assertRaises(FileExistsError):
                await Pipeline(ScriptedBackend(), BASE).run([TASK], output)

    async def test_graph_concurrency_limit_and_join(self):
        active, peak = 0, 0
        async def work(index):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.001)
            active -= 1
            return {'index': index}
        graph = AdkGraph(2)
        out = await graph.batch([(f'job_{i}', lambda i=i: work(i)) for i in range(5)])
        self.assertEqual([r['index'] for r in out], list(range(5)))
        self.assertEqual(peak, 2)

    async def test_cancel_propagates_without_library_update(self):
        class Cancel(ScriptedBackend):
            async def call(self, stage, p):
                raise asyncio.CancelledError()
        pipeline = Pipeline(Cancel(), BASE)
        with self.assertRaises(asyncio.CancelledError):
            await pipeline.run([TASK])
        self.assertEqual(pipeline.library, [])

    async def test_agent_adapter_with_real_adk_runner_and_local_fake_model(self):
        from google.adk.models.base_llm import BaseLlm
        from google.adk.models.llm_response import LlmResponse
        from google.genai import types
        class LocalModel(BaseLlm):
            async def generate_content_async(self, llm_request, stream=False):
                yield LlmResponse(content=types.Content(role='model', parts=[
                    types.Part(text='{"result":{"selected_id":"output_0"}}')]),
                    turn_complete=True)
        backend = AdkAgentBackend(model=LocalModel(model='local-fixture'))
        reply = await backend.call('select', {'task': TASK, 'outputs': [
            {'id': 'output_0', 'deliverable': 'Local fixture answer'}]})
        self.assertEqual(reply['selected_id'], 'output_0')

    async def test_live_backend_parser_and_session_boundary_without_inference(self):
        # Uses the installed ADK Agent schema, with a fake event transport only.
        class Event:
            output = {'result': {'selected_id': 'output_0'}}
            content = None
            usage_metadata = None
            def is_final_response(self): return False
        class FakeRunner:
            def __init__(self, **kwargs):
                self.agent = kwargs['agent']
                assert self.agent.tools == []
            async def run_async(self, **kwargs):
                yield Event()
            async def close(self): pass
        with patch('research.harness2_adk2.legacy_agent_backend.Runner', FakeRunner):
            backend = AdkAgentBackend(model='test-only', max_calls=1)
            reply = await backend.call('select', {'task': TASK, 'outputs': []})
            self.assertEqual(reply['selected_id'], 'output_0')
            with self.assertRaisesRegex(RuntimeError, 'cap'):
                await backend.call('select', {'task': TASK})


class ValidationTests(unittest.TestCase):
    def test_invalid_controls(self):
        for k in (0, 6, True, 1.5):
            with self.assertRaises(ValueError): Pipeline(ScriptedBackend(), BASE, k=k)
        for workers in (0, 17, True):
            with self.assertRaises(ValueError): Pipeline(ScriptedBackend(), BASE, workers=workers)
        with self.assertRaises(ValueError): Pipeline(ScriptedBackend(), BASE, mode='unknown')
