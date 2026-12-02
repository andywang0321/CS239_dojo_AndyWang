"""Host-generated fixed policy factory. Do not edit."""
from pathlib import Path
from policyweave.enforcement import Policy as _Policy

CONTRACT = {'fields': {'declared_item_tool': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'environment_key': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'tutor_result_text': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'selected_hint_level': {'cardinality': 'one', 'type': 'number', 'unit': 'zero_based_hint_index', 'observedAt': None}, 'audited_candidate_text': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'auditor_verdict': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}}}
CALLS = {'tests_run_manifest_invocation': {'evaluator_tool': 'symbol'}, 'start_declared_agent_process': {}, 'run_declared_visible_check': {}, 'observe_tutor_result': {}, 'observe_leak_auditor_verdict': {}, 'display_tutor_answer': {'text': 'symbol', 'level': 'number'}}
MECHANISMS = ('observations',)
INVARIANTS = ()

def make_policy(**options):
    if {'bundle', 'mechanisms', 'invariants', 'observation_contract', 'call_contract'} & options.keys():
        raise ValueError('Cannot override the frozen policy binding.')
    return _Policy(Path(__file__).with_name('rules.dl'), mechanisms=MECHANISMS,
                   invariants=INVARIANTS, observation_contract=CONTRACT, call_contract=CALLS, **options)
