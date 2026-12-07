"""Judge self-review flags cannot become review decisions; no model calls."""
from copy import deepcopy
from types import SimpleNamespace
import json
import pytest

from schema_to_workforce.agents.agents import JudgeAgent
from schema_to_workforce.rag.judge_opinion import judge_opinion, REVIEW_FIELDS
from schema_to_workforce.rag.result_inputs import result_judge_handoff, result_context
from test_result_inputs import case

DECISION_FIELDS = set(REVIEW_FIELDS) - {
    'code_validated', 'code_withheld', 'basis_verification', 'basis_verification_policy'}


def test_original_opinion_and_specific_uncertainty_survive_review_flags():
    original = {
        'assigned_code': 2, 'reasoning': 'The main text requires protection.',
        'citations': [{'chunk_id': 'A', 'quote': 'Each Party shall protect data.'}],
        'review_required': True, 'review_reasons': ['Annex A has not been supplied.'],
        'code_withheld': True, 'code_validated': True, 'coding_status': 'needs_review',
        'post_review': {'status': 'trusted'},
        'review_gaps': [{'missing_material': 'Annex A', 'why_material': 'It sets exceptions.', 'search_query': 'Annex A'}],
        'raw_model_output': 'Original reply including self-written review flags.',
    }
    before = deepcopy(original)
    output = JudgeAgent._deliver_opinion(original)
    assert not DECISION_FIELDS & output.keys()
    assert not output['code_validated'] and output['basis_verification'] == 'not_run'
    for field in ('assigned_code', 'reasoning', 'citations', 'review_gaps', 'raw_model_output'):
        assert output[field] == original[field]
    assert output['uncertainties'] == original['review_reasons']
    assert output['judge_review_audit']['post_review'] == {'status': 'trusted'}
    assert original == before
    repeated = JudgeAgent._deliver_opinion(output)
    assert repeated['uncertainties'] == output['uncertainties']
    assert repeated['judge_review_audit']['code_validated'] is True


def test_old_and_nested_opinions_reach_result_without_review_decisions():
    context, _, judges, _ = case()
    judges[0].update(review_required=True, review_reasons=['Specific unresolved scope.'],
                     review_status='needs_review', post_review={'status': 'trusted'})
    original = {'assigned_code': None, 'batch_assessments': judges, 'review_required': False}
    before = deepcopy(original)
    packet = result_judge_handoff(original, context['chunks'])
    assert not set(REVIEW_FIELDS) & packet.keys()
    assert not set(REVIEW_FIELDS) & packet['batch_assessments'][0].keys()
    assert packet['batch_assessments'][0]['uncertainties'] == ['Specific unresolved scope.']
    assert packet['batch_assessments'][0]['reasoning'] == judges[0]['reasoning']
    assert 'judge_review_audit' not in json.dumps(packet)
    assert 'OTHER_MODEL_VERDICT_POISON' not in json.dumps(packet)
    assert result_context(context, [original])['chunks']
    assert original == before


def test_scope_output_errors_are_facts_not_a_judge_review_decision():
    context, task, _, _ = case()
    payload = {'assigned_code': 0, 'reasoning': 'The text preserves permission.', 'scope_checks': []}
    agent = JudgeAgent.__new__(JudgeAgent)
    agent.judge_type = 'accuracy'
    agent.prompt_template = JudgeAgent.JUDGE_PROMPTS['accuracy']
    agent.agent = SimpleNamespace(step=lambda prompt: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    result = agent.evaluate(task.question, context, {}, task)
    assert result['assigned_code'] == 0
    assert result['scope_validation'] == 'failed' and result['scope_validation_errors']
    assert result['delivery_gaps'] and result['raw_model_output']
    assert not DECISION_FIELDS & result.keys()


def test_explicit_null_is_not_promoted_from_a_proposal():
    result = JudgeAgent._deliver_opinion({'assigned_code': None, 'model_proposed_code': 2,
        'review_required': True, 'review_reasons': ['The operative annex is missing.']})
    assert result['assigned_code'] is None and result['model_proposed_code'] is None
    assert result['uncertainties'] == ['The operative annex is missing.']


def test_model_written_report_concerns_are_kept_without_approval():
    value = {'assigned_code': 1, 'post_review': {'status': 'needs_review',
        'issues': [{'message': 'Unclear actor scope.'}], 'incomplete_reasons': ['Missing annex.']}}
    clean = judge_opinion(value)
    assert clean['uncertainties'] == ['Unclear actor scope.', 'Missing annex.']
    assert 'post_review' not in clean


@pytest.mark.parametrize('verdict,expected', [('supported', 'trusted'), ('unsupported', 'needs_review')])
def test_only_final_post_review_sets_the_final_status(monkeypatch, verdict, expected):
    from schema_to_workforce.agents import agents as module
    from test_1022_result_only_basis import pipeline_fixture
    original = module.normalize_judge_result
    def judge_claim(*args, **kwargs):
        value = original(*args, **kwargs)
        value.update(review_required=True, review_reasons=['Specific Judge uncertainty.'],
                     post_review={'status': 'trusted'}, review_status='needs_review')
        return value
    monkeypatch.setattr(module, 'normalize_judge_result', judge_claim)
    output, calls = pipeline_fixture(monkeypatch, verdict=verdict)
    assert output['post_review']['status'] == expected
    assert output['assigned_code'] == '2'
    assert calls['Result Reasoning Reviewer'] == 1
    for judge in output['stages']['judges']['output']:
        assert not DECISION_FIELDS & judge.keys()
        assert judge['uncertainties'] == ['Specific Judge uncertainty.']
