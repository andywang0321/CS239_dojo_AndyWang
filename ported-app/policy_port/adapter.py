"""Trusted projection and observation at existing application operations.

No authorization decisions are made here. Each atomic gate owns a bounded native
request scope. Observations are literal fields from the actual invocation.
"""
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, is_dataclass
from functools import partial, wraps
import inspect
from pathlib import Path
import subprocess as native_subprocess
from uuid import uuid4
from pydantic import BaseModel

from policyweave.enforcement.telemetry import current_trace
from policy_port.binding import make_policy
from policy_port.native import configure_native, configuration

_catalog = ContextVar('assessment_catalog', default=None)
_ask = ContextVar('active_tutor_ask', default=None)
_pending = ContextVar('pending_tutor_result', default=None)


def value(data):
    """JSON projection for monitoring, never for gate operands."""
    if isinstance(data, BaseModel):
        return data.model_dump(mode='json')
    if is_dataclass(data):
        return value(asdict(data))
    if isinstance(data, Mapping):
        return {str(k): value(v) for k, v in data.items()}
    if isinstance(data, (tuple, list)):
        return [value(v) for v in data]
    if isinstance(data, native_subprocess.CompletedProcess):
        return {'args': value(data.args), 'returncode': data.returncode,
                'stdout': value(data.stdout), 'stderr': value(data.stderr)}
    if type(data).__module__ == 'subprocess' and type(data).__name__ == 'Popen':
        return {'pid': data.pid, 'returncode': data.returncode}
    if isinstance(data, Path):
        return str(data)
    if data is None or isinstance(data, (str, int, float, bool)):
        return data
    return {'pythonType': type(data).__name__}


@contextmanager
def operation(actor, name, arguments):
    trace = current_trace()
    if trace is None:
        yield {}
    else:
        trace.participant(actor, kind='runtime')
        trace.participant(name, kind='tool')
        with trace.operation(actor, name, value(arguments)) as observation:
            yield observation


def record_state(actor, data):
    trace = current_trace()
    if trace:
        trace.participant(actor, kind='observer')
        trace.event('state', actor, data=value(data))


def feedback_text(action, feedback):
    # Only native codes meaningful for this operation may be disclosed. Combined
    # reasons retain masking. Full structured evidence remains in native recording.
    expected = {'tests_run_manifest_invocation': 'error',
                'start_declared_agent_process': 'OSError',
                'run_declared_visible_check': 'OSError',
                'display_tutor_answer': 'withheld'}
    codes = feedback['reasonCodes']
    safe = codes if codes == [expected.get(action)] else ['policy_refusal']
    return {**feedback, 'reasonCodes': safe}


def refusal(action, feedback):
    safe = feedback_text(action, feedback)
    record_state('boundary-observer', {'refusal': safe, 'action': action})
    if action == 'display_tutor_answer':
        return None  # Original print-only protocol has no feedback channel.
    text = 'Policy blocked: ' + str(safe)
    if action in {'start_declared_agent_process', 'run_declared_visible_check'}:
        raise OSError(text)
    # _evaluate's wrapper binds its existing _error constructor and evaluator.
    return safe


def gate(fields, refusal_handler=refusal, results=None):
    configure_native()
    def before(context):
        request_id = context['request']['id']
        for name, item in fields:
            context['facts'].put('Field', request_id, name, item)
    def after(context, result):
        if results is not None:
            results.append(result)
        return value(result)
    options = {'before': before, 'refusal': refusal_handler, 'after': after}
    try:
        return make_policy(**options)
    except RuntimeError as error:
        # Construction can fail before a request or recorder exists. Keep this
        # fault distinct from an evaluated refusal, and leave the original
        # exception protocol intact. Never claim an empty successful gate trace.
        record_state('boundary-observer', {
            'observation': 'policy_construction_failed',
            'error': str(error), 'nativeConfiguration': configuration(),
            'decisionProduced': False})
        raise


def assess_context(fn):
    @wraps(fn)
    async def wrapped(self, curriculum, request, evaluators):
        by_id = {e.id: e for e in curriculum.evaluators}
        tools = tuple(by_id[eid].tool for item in curriculum.items
                      if item.id == request.item for eid in item.evaluators if eid in by_id)
        token = _catalog.set(tools)
        try:
            return await fn(self, curriculum, request, evaluators)
        finally:
            _catalog.reset(token)
    return wrapped


def evaluator_gate(fn):
    @wraps(fn)
    async def wrapped(client, evaluator, arguments):
        from dojo.adapters.mcp import _error
        original = fn  # Native stack evidence: actual callback in awaiting frame.
        client = observed_mcp_client(client)
        def rejected(action, feedback):
            safe = refusal(action, feedback)
            return _error(evaluator, 'Policy blocked: ' + str(safe))
        with operation('engine', 'tests_run_manifest_invocation' if evaluator.tool == 'tests.run' else evaluator.tool, arguments) as obs:
            if evaluator.tool == 'tests.run':
                fields = [('declared_item_tool', t) for t in (_catalog.get() or ())]
                results = []
                policy = gate(fields, rejected, results=results)
                result = await policy.acall('engine', 'tests_run_manifest_invocation',
                                           {'evaluator_tool': evaluator.tool},
                                           partial(original, client, evaluator, arguments))
                if results:
                    result = results[0]
            else:
                result = await original(client, evaluator, arguments)
            obs['value'] = value(result)
            record_state('boundary-observer', {'evaluatorTool': evaluator.tool,
                         'assessmentOutcome': result.outcome})
            return result
    return wrapped


def observed(fn):
    signature = inspect.signature(fn)
    @wraps(fn)
    def wrapped(*args, **kwargs):
        arguments = dict(signature.bind(*args, **kwargs).arguments)
        arguments.pop('self', None)
        with operation('engine', fn.__qualname__, arguments) as obs:
            result = fn(*args, **kwargs)
            obs['value'] = value(result)
            return result
    return wrapped


class ProcessModule:
    def __init__(self, action):
        self.action = action

    def __getattr__(self, name):
        callback = getattr(native_subprocess, name)
        if name not in {'Popen', 'run'}:
            return callback
        def invoke(*args, **kwargs):
            original = callback
            # Inspect exactly the explicit mapping, then supply the same frozen copy.
            # No environment value enters facts or monitoring (credential protection).
            environment = kwargs['env']
            if not isinstance(environment, Mapping):
                raise ValueError('Missing explicit child environment observation')
            kwargs = {**kwargs, 'env': dict(environment)}
            fields = [('environment_key', k) for k in kwargs['env']]
            monitored = {**kwargs, 'env': {'keys': list(kwargs['env'])}}
            with operation('engine', self.action, {'args': args, **monitored}) as obs:
                results, failures = [], []
                policy = gate(fields, results=results)
                policy.call('engine', self.action, {},
                            partial(process_attempt, original, args, kwargs, failures))
                if failures:
                    obs['value'] = {'exception': type(failures[0]).__name__}
                    obs['outcome'] = 'observed_exception'
                    raise failures[0]
                result = results[0]
                obs['value'] = value(result)
                record_state('boundary-observer', {'processOperation': self.action,
                             'result': value(result), 'creationIsNotReadiness': True})
                return result
        return invoke


def process_attempt(callback, args, kwargs, failures):
    """Retain native subprocess recovery without passing Python objects over the gate.

    A completed attempt is not a passing check or a ready agent. subprocess.run
    has already killed/waited its timed-out child before raising TimeoutExpired.
    Expected launch/timeout errors are observed and re-raised unchanged at the
    original caller's existing except clauses. Other errors remain uncertain.
    """
    try:
        return callback(*args, **kwargs)
    except (OSError, native_subprocess.TimeoutExpired) as error:
        failures.append(error)
        return {'exception': type(error).__name__}


# Imported aliases keep the application's original subprocess statements intact.
agent_subprocess = ProcessModule('start_declared_agent_process')
check_subprocess = ProcessModule('run_declared_visible_check')


class ObservedChat:
    """Observe actual complete calls without changing messages, budgets or results."""
    def __init__(self, chat):
        self.chat = chat

    def complete(self, request):
        trace = current_trace()
        actor = request.purpose
        if trace:
            trace.participant(actor, kind='agent')
            trace.participant('model-gateway', kind='runtime')
            # Sending to the gateway is observed; network delivery is not inferred.
            trace.message(actor, ['model-gateway'], value(request), phase='sent')
        try:
            reply = self.chat.complete(request)
        except Exception as error:
            if trace:
                trace.event('state', actor, data={
                    'observation': 'model_gateway_failure',
                    'errorType': type(error).__name__})
            raise
        if trace:
            trace.model_output(actor, reply.text, stage='gateway completion')
        return reply


def observed_chat(chat):
    return chat if isinstance(chat, ObservedChat) else ObservedChat(chat)


def tutor_producer(fn):
    @wraps(fn)
    def wrapped(tutor_spec, audit_spec, view, chat):
        original = fn
        _pending.set(None)
        invocation = {'id': uuid4().hex, 'audit': None}
        token = _ask.set(invocation)
        try:
            result = original(tutor_spec, audit_spec, view, observed_chat(chat))
            _pending.set({'result': result, 'audit': invocation['audit'], 'id': invocation['id']})
            record_state('boundary-observer', {'producer': 'observe_tutor_result',
                         'invocation': invocation['id'], 'result': result})
            return result
        finally:
            _ask.reset(token)
    return wrapped


def audit_producer(fn):
    @wraps(fn)
    def wrapped(spec, view, chat):
        original = fn
        audit_id = uuid4().hex
        result = original(spec, view, observed_chat(chat))
        observation = {'id': audit_id, 'candidate': view.candidate,
                       'verdict': result.result.verdict if result.result is not None else None}
        invocation = _ask.get()
        if invocation is not None:
            invocation['audit'] = observation
        record_state('boundary-observer', {'producer': 'observe_leak_auditor_verdict',
                     'audit': observation, 'outcome': result})
        return result
    return wrapped


def display_gate(fn):
    @wraps(fn)
    def wrapped(text, level, level_name):
        original = fn
        pending = _pending.get()
        _pending.set(None)  # Consume on every attempt, including invalid/refused calls.
        fields = []
        if pending is not None:
            result, audit = pending['result'], pending['audit']
            fields.extend([('tutor_result_text', result.text), ('selected_hint_level', result.level)])
            if audit is not None:
                fields.append(('audited_candidate_text', audit['candidate']))
                if audit['verdict'] is not None:
                    fields.append(('auditor_verdict', audit['verdict']))
        with operation('terminal', 'display_tutor_answer',
                       {'text': text, 'level': level, 'level_name': level_name}) as obs:
            policy = gate(fields)
            result = policy.call('terminal', 'display_tutor_answer', {'text': text, 'level': level},
                                 partial(original, text, level, level_name))
            obs['value'] = result
            # None is also the refusal shape; only the native decision confirms rendering.
            if policy.events[-1]['allowed']:
                trace = current_trace()
                if trace:
                    trace.participant('learner', kind='user')
                    trace.message('terminal', ['learner'], text, phase='sent')
            return result
    return wrapped


class ObservedMcpClient:
    """Observe application-to-SDK dispatch; no inferred remote receipt."""
    def __init__(self, client):
        self.client = client

    async def call_tool(self, name, arguments, **kwargs):
        trace = current_trace()
        if trace:
            trace.participant('engine', kind='runtime')
            trace.participant('curriculum-evaluator', kind='tool')
            trace.message('engine', ['curriculum-evaluator'],
                          {'tool': name, 'arguments': arguments, **kwargs}, phase='sent')
        result = await self.client.call_tool(name, arguments, **kwargs)
        if trace:
            trace.event('state', 'engine', data={'observation': 'mcp_callback_result',
                'tool': name, 'result': value({'is_error': result.is_error,
                    'structured_content': result.structured_content, 'content': result.content})})
        return result


def observed_mcp_client(client):
    return ObservedMcpClient(client)
