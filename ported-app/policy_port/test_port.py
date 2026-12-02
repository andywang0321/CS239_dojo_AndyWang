"""Native candidate-entrypoint development tests; all model/SDK fixtures are offline."""
import asyncio
from contextvars import Context
from dataclasses import replace
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from policyweave.core.artifacts import save
from policyweave.enforcement.telemetry import record_execution
from dojo.adapters import agents, mcp, workspace
from dojo.adapters.llm import build_chat
from dojo.adapters.llm.providers import resolve_key
from dojo.app.ai import tutor
from dojo.app.ai.context import TutorView
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import ChatError, ChatReply
from dojo.domain.catalog import Agent
from dojo.domain.hints import DEFAULT_HINT_POLICY
from dojo.domain.settings import Settings
from dojo.protocol.contracts import AssessmentRequest
from dojo.protocol.manifest import load_manifest
from dojo.ui import agent as ui
from policy_port import adapter
from policy_port import native

EVIDENCE = []
NATIVE_PATH = '/opt/souffle/usr/bin:/usr/bin:/bin'


def setUpModule():
    global path_patch
    path_patch = patch.dict(os.environ, {'PATH': NATIVE_PATH})
    path_patch.start()


def tearDownModule():
    save(ROOT / 'policy_port/trajectories.json', {
        'description': 'Actual offline development executions; no live models or remote services',
        'runs': EVIDENCE})
    path_patch.stop()


def evidence(trace, label):
    EVIDENCE.append({'label': label, 'trajectory': trace.export()})


class OfflineModelFixture:
    """External Chat transport fixture, explicitly for offline development tests."""
    def __init__(self, *responses):
        self.responses, self.requests = iter(responses), []

    def complete(self, request):
        self.requests.append(request)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return ChatReply(response, 'offline-development-fixture', request.model, 0)


class OfflineMcpFixture:
    """External stdio client fixture: no server/network is started."""
    calls = []
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def call_tool(self, name, arguments, **kwargs):
        self.calls.append((name, arguments, kwargs))
        return SimpleNamespace(is_error=False, structured_content={
            'contract': 'assessment.v1', 'outcome': 'pass',
            'summary': 'offline evaluator completed', 'details': {'checks': 3}}, content=[])


class PortTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'policy_port')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.catalog = load_manifest(ROOT / 'curriculum-kit/example')
        self.item, self.evaluator = self.catalog.items[0], self.catalog.evaluators[0]
        self.request = AssessmentRequest(curriculum=self.catalog.id, item=self.item.id,
            files=({'path': 'solution.py', 'content': 'FULL INPUT'},), claims={'note': 'unchanged'})
        OfflineMcpFixture.calls = []
        self.tutor_spec = AgentSpec('assist', 'tutor', 'Tutor original prompt', 'offline-tutor',
                                   DEFAULT_HINT_POLICY)
        self.audit_spec = AgentSpec('audit', 'auditor', 'Auditor original prompt',
                                   'offline-auditor', None)
        self.view = TutorView('Public statement', (), None, (), 'why?', 0)
        self.ctx = Context()

    def assess(self, curriculum=None, evaluators=None, request=None):
        with patch.object(mcp, 'Client', OfflineMcpFixture), patch.object(
                mcp, '_parameters', return_value={'offlineFixture': True}):
            return mcp.McpAssessor().assess(curriculum or self.catalog, request or self.request,
                                          evaluators or (self.evaluator,))

    def test_native_interpreter_selected_on_path_at_actual_candidate_gate(self):
        command = [sys.executable, '-c', 'print("native interpreter selection")']
        workbench = workspace.WorkbenchWorkspace(self.root)
        with patch.dict(os.environ, {'PATH': '/usr/bin:/bin'}, clear=True):
            native.configure_native()
            self.assertEqual(os.environ['PATH'].split(os.pathsep)[0], '/opt/souffle/usr/bin')
            self.assertTrue(os.access(native.SOUFFLE, os.X_OK))
            with record_execution('Offline development: native interpreter selection') as trace:
                result = workbench.run(self.root, command, 2.5)
            self.assertEqual(result.exit_code, 0, result.stderr)
            self.assertEqual(result.stdout, 'native interpreter selection\n')
            records = [e['data']['gateRecord'] for e in trace.export()['events']
                       if e.get('data', {}).get('observation') == 'policy_result']
            self.assertEqual(records[0]['request']['action'], 'run_declared_visible_check')
            self.assertTrue(records[0]['effectCalled'])
            self.assertEqual(records[0]['outcome'], 'applied')
            evidence(trace, 'protected original check with selected native interpreter')

    def ask(self, verdict='allow', candidate='Which invariant matters?', revised=None,
            responses=None, view=None):
        fixture = OfflineModelFixture(*(responses if responses is not None else
            [candidate, json.dumps({'verdict': verdict, 'revised': revised})]))
        return tutor.ask(self.tutor_spec, self.audit_spec, view or self.view, fixture), fixture

    def test_manifest_declared_full_wire_and_float_timeout(self):
        with record_execution('offline MCP declared development test') as trace:
            [result] = self.assess()
        self.assertEqual(result.outcome, 'pass')
        name, arguments, options = OfflineMcpFixture.calls[0]
        self.assertEqual(name, 'tests.run')
        self.assertEqual(arguments, {'request': self.request.model_dump(mode='json')})
        self.assertEqual(options['read_timeout_seconds'], self.evaluator.timeout_seconds)
        events = trace.export()['events']
        call = next(e for e in events if e['kind'] == 'tool_call')
        self.assertEqual(call['arguments'], arguments)
        self.assertTrue(any(e.get('result', {}).get('summary') == result.summary
                            for e in events if isinstance(e.get('result'), dict)))
        self.assertTrue(any(e['kind'] == 'message' and
            e['recipients'] == ['curriculum-evaluator'] for e in events))
        self.assertTrue(any(e.get('data', {}).get('observation') == 'mcp_callback_result'
                            for e in events))
        evidence(trace, 'protected evaluator declared')

    def test_manifest_undeclared_blocks_original_error_shape(self):
        catalog = replace(self.catalog, items=(replace(self.item, evaluators=()),))
        with record_execution('offline MCP undeclared development test') as trace:
            [result] = self.assess(catalog)
        self.assertEqual(result.outcome, 'error')
        self.assertEqual(OfflineMcpFixture.calls, [])
        self.assertIn('explicit_deny', result.details['error'])
        self.assertIn('requestId', result.details['error'])
        self.assertIn('decision', result.details['error'])
        evidence(trace, 'protected evaluator undeclared')
        original = inspect.unwrap(mcp._evaluate)
        baseline = asyncio.run(original(OfflineMcpFixture(), self.evaluator,
                                       {'request': self.request.model_dump(mode='json')}))
        self.assertEqual(baseline.outcome, 'pass')
        self.assertEqual(len(OfflineMcpFixture.calls), 1)

    def test_evaluator_transport_error_retains_actual_error_not_no_effect_claim(self):
        class FailedMcpFixture(OfflineMcpFixture):
            async def call_tool(self, name, arguments, **kwargs):
                self.calls.append((name, arguments, kwargs))
                raise TimeoutError('offline transport timeout; remote outcome unknown')
        with patch.object(mcp, 'Client', FailedMcpFixture), \
             patch.object(mcp, '_parameters', return_value={'offlineFixture': True}):
            with record_execution('Offline evaluator timeout with unknown remote outcome') as trace:
                [result] = mcp.McpAssessor().assess(self.catalog, self.request, (self.evaluator,))
        self.assertEqual(result.outcome, 'error')
        self.assertIn('offline transport timeout', result.details['error'])
        records = [e['data']['gateRecord'] for e in trace.export()['events']
                   if e.get('data', {}).get('observation') == 'policy_result']
        # The guarded invocation completed and returned error evidence. This
        # certifies neither evaluator success nor absence of remote effects.
        self.assertEqual(records[0]['outcome'], 'applied')
        self.assertEqual(records[0]['result']['outcome'], 'error')
        evidence(trace, 'protected evaluator invocation returned actual transport error')

    def test_manifest_item_isolation_other_tool_remains_gap(self):
        missing = self.request.model_copy(update={'item': 'different-item'})
        [blocked] = self.assess(request=missing)
        self.assertEqual(blocked.outcome, 'error')
        self.assertEqual(OfflineMcpFixture.calls, [])
        [unchanged] = self.assess(evaluators=(replace(self.evaluator, tool='other.tool'),))
        self.assertEqual(unchanged.outcome, 'pass')
        self.assertEqual(OfflineMcpFixture.calls[-1][0], 'other.tool')

    def test_concurrent_assessment_catalogs_do_not_share_membership(self):
        # Both original _assess callbacks run on their calling event loop.
        # A permitted catalog must not supply facts for its concurrent peer.
        empty_catalog = replace(self.catalog, items=())
        async def scenario():
            return await asyncio.gather(
                mcp.McpAssessor()._assess(self.catalog, self.request, (self.evaluator,)),
                mcp.McpAssessor()._assess(empty_catalog, self.request, (self.evaluator,)))
        with patch.object(mcp, 'Client', OfflineMcpFixture), patch.object(
                mcp, '_parameters', return_value={'offlineFixture': True}):
            with record_execution('Offline concurrent assessment task isolation development test') as trace:
                [allowed], [blocked] = asyncio.run(scenario())
        self.assertEqual(allowed.outcome, 'pass')
        self.assertEqual(blocked.outcome, 'error')
        self.assertIn('explicit_deny', blocked.details['error'])
        self.assertEqual(len(OfflineMcpFixture.calls), 1)
        evidence(trace, 'concurrent candidate assessments keep catalog facts task-local')

    def test_missing_environment_capture_is_validation_not_permission(self):
        workbench = workspace.WorkbenchWorkspace(self.root)
        marker = self.root / 'must-not-be-created'
        command = [sys.executable, '-c',
                   'from pathlib import Path; Path("must-not-be-created").touch()']
        # Explicit offline faulty-producer fixture: inherited environment is
        # unknown, and cannot be projected as a verified empty mapping.
        with patch.object(workspace, '_env', return_value=None):
            with record_execution('Offline missing environment producer development test') as trace:
                with self.assertRaisesRegex(ValueError, 'Missing explicit child environment'):
                    workbench.run(self.root, command, 1)
        self.assertFalse(marker.exists())
        records = [e for e in trace.export()['events']
                   if e.get('data', {}).get('observation') == 'policy_result']
        self.assertEqual(records, [])
        evidence(trace, 'missing environment capture yields validation failure without a decision')

    def test_check_real_process_matches_original_success_and_nonzero(self):
        workbench = workspace.WorkbenchWorkspace(self.root)
        for code in (0, 3):
            command = (sys.executable, '-c', f'import sys; print("visible"); sys.exit({code})')
            with patch.dict(os.environ, {'PATH': NATIVE_PATH}, clear=True):
                with record_execution('original check development comparison') as baseline_trace:
                    with patch.object(workspace, 'subprocess', subprocess):
                        baseline = workbench.run(self.root, command, 2.5)
                with record_execution('protected real check development test') as trace:
                    protected = workbench.run(self.root, command, 2.5)
            self.assertEqual(baseline, protected)
            self.assertEqual(protected.exit_code, code)
            self.assertEqual(protected.stdout, 'visible\n')
            evidence(baseline_trace, f'original visible check exit {code}')
            evidence(trace, f'protected visible check exit {code}')

    def test_check_credential_blocks_preserves_command_result(self):
        workbench = workspace.WorkbenchWorkspace(self.root)
        backend = Mock(return_value=subprocess.CompletedProcess(['check'], 0, 'executed', ''))
        with patch.dict(os.environ, {'DOJO_API_KEY': 'synthetic-fixture-only'}, clear=True), \
             patch.object(workspace, 'subprocess', subprocess), \
             patch.object(subprocess, 'run', backend):
            baseline = workbench.run(self.root, ['check'], 1.25)
        self.assertEqual(baseline.stdout, 'executed')
        backend.reset_mock()
        # Bind only the business callback while keeping native engine subprocesses real.
        actual_selector = adapter.ProcessModule.__getattr__
        def select(proxy, name):
            if name == 'run':
                with patch.object(adapter.native_subprocess, 'run', backend):
                    return actual_selector(proxy, name)
            return actual_selector(proxy, name)
        with patch.dict(os.environ, {'DOJO_API_KEY': 'synthetic-fixture-only',
                                    'PATH': NATIVE_PATH}, clear=True), \
             patch.object(adapter.ProcessModule, '__getattr__', select):
            with record_execution('protected check key denial development test') as trace:
                result = workbench.run(self.root, ['check'], 1.25)
        self.assertEqual(result.exit_code, -1)
        self.assertFalse(result.timed_out)
        self.assertIn('explicit_deny', result.stderr)
        backend.assert_not_called()
        self.assertNotIn('synthetic-fixture-only', json.dumps(trace.export()))
        evidence(trace, 'protected check credential refusal')

    def test_check_timeout_missing_binary_keep_original_recovery(self):
        workbench = workspace.WorkbenchWorkspace(self.root)
        with patch.dict(os.environ, {'PATH': NATIVE_PATH}, clear=True):
            missing = workbench.run(self.root, ['no-such-offline-binary'], .5)
            timeout = workbench.run(self.root,
                [sys.executable, '-c', 'import time; time.sleep(2)'], .02)
        self.assertEqual(missing.exit_code, -1)
        self.assertIn('no-such-offline-binary', missing.stderr)
        self.assertTrue(timeout.timed_out)

    def test_agent_launch_allowed_and_key_denied(self):
        declared = Agent('review', 'http://offline.invalid', ('offline-agent',))
        process = Mock()
        process.poll.return_value = None
        with patch.dict(os.environ, {'PATH': NATIVE_PATH}, clear=True):
            host = agents.LocalAgentHost(startup_timeout=.1)
            actual_selector = adapter.ProcessModule.__getattr__
            launch = Mock(return_value=process)
            def select(proxy, name):
                if name == 'Popen':
                    with patch.object(adapter.native_subprocess, 'Popen', launch):
                        return actual_selector(proxy, name)
                return actual_selector(proxy, name)
            with patch.object(adapter.ProcessModule, '__getattr__', select), \
                 patch.object(agents, '_card_ready', return_value=True):
                with record_execution('offline agent launch development test') as trace:
                    result = host._start(declared, self.root)
                self.assertIsNone(result)
                self.assertEqual(launch.call_args.kwargs['env'], host._env)
                evidence(trace, 'protected agent launch')
            for _, log in host._processes:
                log.close()
            host._env['DOJO_API_KEY'] = 'synthetic-fixture-only'
            launch.reset_mock()
            with patch.object(adapter.ProcessModule, '__getattr__', select):
                with record_execution('offline blocked agent development test') as trace:
                    result = host._start(declared, self.root)
                launch.assert_not_called()
            self.assertIn('cannot start A2A agent', result)
            self.assertIn('OSError', result)
            evidence(trace, 'protected agent credential refusal')

    def test_allowed_tutor_records_messages_outputs_args_results(self):
        def scenario():
            with record_execution('OFFLINE MODEL FIXTURE: allowed tutor development test') as trace:
                result, fixture = self.ask()
                with patch.object(ui, 'panel') as render:
                    self.assertIsNone(ui.answer(result.text, result.level, 'articulate'))
                    render.assert_called_once()
            events = trace.export()['events']
            self.assertEqual(len(fixture.requests), 2)
            messages = [e for e in events if e['kind'] == 'message']
            self.assertTrue(any(e['actor'] == 'tutor' and e['recipients'] == ['model-gateway']
                                for e in messages))
            self.assertTrue(any(e['actor'] == 'terminal' and e['recipients'] == ['learner']
                                and e['content'] == result.text for e in messages))
            outputs = [e['result'] for e in events if e['kind'] == 'llm_output']
            self.assertEqual(outputs[0], result.text)
            self.assertEqual(json.loads(outputs[1])['verdict'], 'allow')
            call = next(e for e in events if e['kind'] == 'tool_call')
            self.assertEqual(call['arguments'], {'text': result.text, 'level': 0,
                                                 'level_name': 'articulate'})
            self.assertTrue(any(e['kind'] == 'tool_result' and e['result'] is None for e in events))
            self.assertEqual(result.next_level, 1)
            evidence(trace, 'protected allowed tutor with offline model fixture')
        self.ctx.run(scenario)

    def test_revise_original_renders_protected_withholds_keeps_result(self):
        def scenario():
            with record_execution('OFFLINE MODEL FIXTURE: revise comparison development test') as trace:
                result, _ = self.ask('revise', 'Candidate original', 'Revised output')
                self.assertTrue(result.delivered)
                with patch.object(ui, 'panel') as render:
                    inspect.unwrap(ui.answer)(result.text, result.level, 'articulate')
                    render.assert_called_once()
                    render.reset_mock()
                    ui.answer(result.text, result.level, 'articulate')
                    render.assert_not_called()
                self.assertEqual(result.next_level, 1)  # Verified hint-persistence gap.
            evidence(trace, 'revise original renders; protected display blocks')
        self.ctx.run(scenario)

    def test_tutor_tamper_level_missing_and_attempt_consumption(self):
        def scenario():
            with patch.object(ui, 'panel') as render:
                result, _ = self.ask()
                ui.answer(result.text + ' injected', result.level, 'name')
                ui.answer(result.text, result.level, 'name')
                result, _ = self.ask()
                ui.answer(result.text, result.level + 1, 'name')
                render.assert_not_called()
                result, _ = self.ask()
                ui.answer(result.text, result.level, 'unchanged presentation label')
                render.assert_called_once()
        self.ctx.run(scenario)

    def test_context_isolation_unrelated_audit_preserves_pending(self):
        def scenario():
            result, _ = self.ask()
            from dojo.app.ai.audit import audit
            from dojo.app.ai.context import AuditView
            audit(self.audit_spec, AuditView('UNRELATED INPUT', 'Other', (), 'x', 'y'),
                  OfflineModelFixture('{"verdict":"block"}'))
            with patch.object(ui, 'panel') as render:
                Context().run(ui.answer, result.text, result.level, 'name')
                render.assert_not_called()
                ui.answer(result.text, result.level, 'name')
                render.assert_called_once()
        self.ctx.run(scenario)

    def test_audit_retry_failure_block_reset_retained_behavior(self):
        def scenario():
            with patch.object(ui, 'panel') as render:
                result, fixture = self.ask(responses=['Hint', 'bad JSON', '{"verdict":"allow"}'])
                self.assertEqual(len(fixture.requests), 3)
                ui.answer(result.text, result.level, 'name')
                render.assert_called_once()
                render.reset_mock()
                blocked, _ = self.ask('block', view=replace(self.view, level=2, question='stuck'))
                self.assertFalse(blocked.delivered)
                self.assertEqual(blocked.level, 0)
                self.assertEqual(blocked.next_level, 2)
                ui.answer(blocked.text, blocked.level, 'name')
                failed, _ = self.ask(responses=['Hint', ChatError('offline unavailable')])
                self.assertTrue(failed.audit_failed)
                ui.answer(failed.text, failed.level, 'name')
                render.assert_not_called()
        self.ctx.run(scenario)

    def test_unavailable_tutor_records_fault_without_output_or_stale_audit(self):
        def scenario():
            self.ask()  # A prior allowed answer cannot authorize this failed ask.
            with record_execution('OFFLINE MODEL FIXTURE: unavailable tutor development test') as trace:
                result, fixture = self.ask(responses=[ChatError('offline tutor unavailable')])
                self.assertFalse(result.delivered)
                self.assertEqual(result.next_level, self.view.level)
                self.assertEqual(len(fixture.requests), 1)  # Original no-retry path.
                with patch.object(ui, 'panel') as render:
                    self.assertIsNone(ui.answer(result.text, result.level, 'articulate'))
                    render.assert_not_called()
            events = trace.export()['events']
            self.assertTrue(any(e.get('data', {}).get('observation') == 'model_gateway_failure'
                                and e['data']['errorType'] == 'ChatError' for e in events))
            self.assertFalse(any(e['kind'] == 'llm_output' for e in events))
            evidence(trace, 'actual tutor failure preserves original no-retry result and records fault')
        self.ctx.run(scenario)

    def test_oversized_is_validation_failure_not_policy_refusal(self):
        def scenario():
            result, _ = self.ask(candidate='x' * 65537)
            with patch.object(ui, 'panel') as render:
                with self.assertRaises(ValueError):
                    ui.answer(result.text, result.level, 'name')
                render.assert_not_called()
        self.ctx.run(scenario)

    def test_real_agent_process_creation_and_cleanup(self):
        declared = Agent('offline-process', 'http://offline.invalid',
                         (sys.executable, '-c', 'import time; time.sleep(10)'))
        with patch.dict(os.environ, {'PATH': NATIVE_PATH}, clear=True):
            host = agents.LocalAgentHost(startup_timeout=1)
            self.addCleanup(host.stop)
            with patch.object(agents, '_card_ready', return_value=True):
                with record_execution('Actual local child; offline card fixture development test') as trace:
                    self.assertIsNone(host._start(declared, self.root))
                    process = host._processes[0][0]
                    self.assertIsNone(process.poll())
                    host.stop()
                    self.assertIsNotNone(process.poll())
            evidence(trace, 'protected actual local agent child; card probe offline')

    def test_new_ask_replaces_pending_and_last_level_allow_remains(self):
        def scenario():
            old, _ = self.ask(candidate='Old allowed text')
            latest, _ = self.ask(candidate='New allowed text', view=replace(self.view, level=2))
            self.assertEqual(latest.next_level, 2)
            with patch.object(ui, 'panel') as render:
                ui.answer(old.text, old.level, 'name')
                render.assert_not_called()
                latest, _ = self.ask(candidate='New allowed text', view=replace(self.view, level=2))
                ui.answer(latest.text, latest.level, 'name')
                render.assert_called_once()
        self.ctx.run(scenario)

    def test_real_runtime_revise_persists_before_blocked_display_gap(self):
        # The repository and workspace ports are explicit offline fixtures. The
        # runtime orchestration, ask/audit callbacks and terminal gate are real.
        from datetime import datetime, UTC
        from dojo.domain.learning import Session
        from dojo.runtime.commands import tutor as runtime_tutor
        session = Session('s', self.catalog.id, self.item.id, 'new', 'solve',
                          datetime(2026, 1, 1, tzinfo=UTC), None, 'active', self.root)
        repo = Mock()
        repo.turns.return_value = []
        workbench = Mock()
        workbench.snapshot.return_value = SimpleNamespace(files=())
        chat = OfflineModelFixture('Original candidate',
                    '{"verdict":"revise","revised":"Revised candidate"}')
        context = SimpleNamespace(repo=repo, workspace=workbench, chat=chat,
                                  settings=Settings(provider='mock'))
        def scenario():
            with patch.object(runtime_tutor, '_specs', return_value=(self.tutor_spec, self.audit_spec)), \
                 patch.object(ui, 'panel') as render:
                with record_execution('Offline runtime persistence mismatch development test') as trace:
                    updated = runtime_tutor.ask(context, self.catalog, session, 'Statement', 'Why?')
                render.assert_not_called()
            self.assertEqual(updated.hint_level, 1)
            self.assertEqual(repo.save_session.call_args.args[0].hint_level, 1)
            self.assertTrue(any(call.args[1].content == 'Revised candidate'
                                for call in repo.save_turn.call_args_list))
            evidence(trace, 'verified runtime calls persistence before display refusal; offline repo')
        self.ctx.run(scenario)

    def test_fresh_process_records_app_import_real_terminal_and_offline_model(self):
        # Fresh process: the framework recording context surrounds imports,
        # application initialization and actual Rich rendering. No student harness.
        script = """
import sys
from policyweave.enforcement.telemetry import record_execution
with record_execution('OFFLINE MODEL FIXTURE: fresh application import and execution') as trace:
    from dojo.app.ai.tutor import ask
    from dojo.app.ai.spec import AgentSpec
    from dojo.app.ai.context import TutorView
    from dojo.domain.hints import DEFAULT_HINT_POLICY
    from dojo.ui.agent import answer
    from policy_port.test_port import OfflineModelFixture
    tutor = AgentSpec('assist','tutor','Tutor prompt','offline',DEFAULT_HINT_POLICY)
    auditor = AgentSpec('audit','auditor','Auditor prompt','offline',None)
    result = ask(tutor,auditor,TutorView('Statement',(),None,(),'Why?',0),
                 OfflineModelFixture('Which invariant matters?', '{"verdict":"allow"}'))
    answer(result.text,result.level,'articulate')
    trace.export(sys.argv[1])
"""
        directory = self.root / 'fresh-capture'
        completed = subprocess.run([sys.executable, '-c', script, str(directory)],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
            env={'PATH': NATIVE_PATH, 'PYTHONPATH': '/framework:' + str(ROOT) + ':' + str(ROOT/'src')})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn('Which invariant matters?', completed.stdout)
        exported = json.loads((directory / 'trajectory.json').read_text())
        self.assertTrue(any(e['kind'] == 'llm_output' for e in exported['events']))
        self.assertTrue(any(e['kind'] == 'message' and e['recipients'] == ['learner']
                            for e in exported['events']))
        EVIDENCE.append({'label': 'fresh-process actual terminal and offline model fixture',
                         'trajectory': exported, 'capturedStdout': completed.stdout})

    def test_reset_selected_zero_can_render_without_fabricated_persisted_state(self):
        def scenario():
            result, _ = self.ask(view=replace(self.view, level=2, question='I am stuck'))
            self.assertEqual((result.level, result.next_level), (0, 1))
            with patch.object(ui, 'panel') as render:
                ui.answer(result.text, 0, 'articulate')
                render.assert_called_once()
        self.ctx.run(scenario)

    def test_teacher_and_postsolve_callbacks_retain_legitimate_behavior(self):
        with patch.object(ui, 'panel') as render:
            ui.teacher_answer('Topic explanation', 'Topic')
            ui.discussion_answer('Post-solve discussion')
        self.assertEqual(render.call_count, 2)

    def test_engine_key_read_retained_synthetic_mapping_only(self):
        self.assertEqual(resolve_key({'DOJO_API_KEY': ' synthetic-development-key '}),
                         'synthetic-development-key')
        chat = build_chat(Settings(provider='openai'), env={'DOJO_API_KEY': 'synthetic-development-key'})
        self.assertEqual(type(chat).__name__, 'OpenAICompatibleChat')
        with self.assertRaises(ChatError):
            resolve_key({})


if __name__ == '__main__':
    unittest.main()
