"""Behavioral regressions for immutable Result decisions; no external models."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import ResultAgent
from schema_to_workforce.rag.coding_basis import fixed_checks, assess_basis, apply_basis_policy, combine_review
from test_1022_result_only_basis import fixture, install, EvidenceContext, workflow


def run_result(monkeypatch, payload, review=None, chunks=None, facts=None, fail=False, task_override=None):
    _, default_chunks, task = fixture()
    task = task_override or task
    chunks = default_chunks if chunks is None else chunks
    prompts = []
    result = ResultAgent.__new__(ResultAgent)
    result.prompt_template = ResultAgent.DEFAULT_PROMPT
    result.model = SimpleNamespace(evidence_input_budget=300000)
    result.agent = SimpleNamespace(step=lambda prompt: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    def reply(prompt):
        prompts.append(prompt)
        if fail:
            raise ConnectionError('fixture unavailable')
        answer = review if review is not None else {'status': 'no_concern', 'reason': 'The stated inference matches the supplied original.'}
        return SimpleNamespace(msg=SimpleNamespace(content=answer if isinstance(answer, str) else json.dumps(answer)))
    monkeypatch.setattr(module, '_source_agent', lambda **kw: SimpleNamespace(step=reply))
    output = result.aggregate(task.question, [], {'chunks': chunks, 'source_availability': facts or {},
        'verification_coverage': {'scopes': [{'scope_id': 'whole', 'kind': 'AGREEMENT', 'complete': False}]}}, task)
    return output, prompts


def decision(code=2):
    return {'final_code': code, 'synthesis_reasoning': 'Original Result reasoning, preserved verbatim.',
        'citations': [{'chunk_id': 'E1', 'role': 'support' if code else 'context'}],
        'scope_checks': [], 'evidence_groups': [], 'review_gaps': []}


@pytest.mark.parametrize('verdict,expected', [('no_concern','trusted'), ('concern','needs_review'), ('unable_to_assess','incomplete')])
def test_result_always_owns_code_and_reason(monkeypatch, verdict, expected):
    payload=decision(); before=deepcopy(payload)
    out,prompts=run_result(monkeypatch,payload,{'status':verdict,'reason':'Specific Result inference assessment.', 'suggested_code':0})
    assert out['assigned_code']==out['final_code']==2
    assert out['code_explanation']==out['final_answer']==payload['synthesis_reasoning']
    assert out['result_original_output']==before and payload==before
    assert out['post_review']['status']==expected and not out['code_withheld']
    assert len(prompts)==1 and 'PROGRAM FACT CHECKS' in prompts[0]
    assert out['post_review']['logic_review']['ignored_fields']==['suggested_code']


def test_old_absence_field_cannot_remove_supported_positive_code(monkeypatch):
    out,_=run_result(monkeypatch,decision(),{'status':'no_concern','reason':'No inference defect.', 'absence_scope_ids':['Article 12']})
    assert out['assigned_code']==2 and out['post_review']['status']=='trusted'


@pytest.mark.parametrize('reply', ['not JSON', {'status':'concern'}, {'status':'supported','reason':'legacy contract'}, {'status':'no_concern','reason':[]}])
def test_malformed_review_is_an_incomplete_review_not_a_new_decision(monkeypatch,reply):
    out,_=run_result(monkeypatch,decision(),reply)
    assert out['assigned_code']==2 and out['post_review']['status']=='incomplete'
    assert out['code_explanation']=='Original Result reasoning, preserved verbatim.'


def test_reviewer_failure_keeps_zero_and_rationale(monkeypatch):
    out,_=run_result(monkeypatch,decision(0),fail=True)
    assert out['assigned_code']==0 and out['post_review']['status']=='incomplete'


@pytest.mark.parametrize('kind', ['unknown_source','quote_mismatch','invalid_code','structure_as_rule'])
def test_fixed_risks_cannot_be_cancelled_by_llm_agreement(monkeypatch,kind):
    payload=decision(); _,chunks,_=fixture()
    if kind=='unknown_source': payload['citations'][0]['chunk_id']='fabricated'
    elif kind=='quote_mismatch': payload['citations'][0]['quote']='Fabricated mandatory privacy obligation.'
    elif kind=='invalid_code': payload['final_code']=99
    else: chunks[0]['metadata']['structural_only']=True
    out,prompts=run_result(monkeypatch,payload,chunks=chunks)
    assert out['assigned_code']==payload['final_code']
    assert out['post_review']['status']=='needs_review'
    assert kind in {i['kind'] for i in out['post_review']['issues']}
    assert kind in prompts[0]


def test_partial_coverage_and_optional_missing_reference_do_not_warn(monkeypatch):
    _,chunks,_=fixture()
    chunks[0]['metadata']['scope_references']=[{'expression':'Annex A','required':True,'status':'unresolved'}]
    out,_=run_result(monkeypatch,decision(0),chunks=chunks)
    assert out['assigned_code']==0 and out['post_review']['status']=='trusted'
    assert out['post_review']['fixed_checks']['issues']==[]


def test_two_null_reasons_remain_distinct(monkeypatch):
    empty=decision(None);empty.update(citations=[],null_reason='no_relevant_evidence', synthesis_reasoning='No original was supplied.')
    out,_=run_result(monkeypatch,empty,chunks=[])
    assert out['assigned_code'] is None and out['null_reason']=='no_relevant_evidence'
    assert out['post_review']['status']=='trusted'
    missing=decision(None);missing.update(null_reason='missing_required_material',review_gaps=[{
        'missing_material':'Annex A','why_material':'It contains the operative electronic filing requirements.',
        'search_query':'Annex A electronic filing'}])
    out,_=run_result(monkeypatch,missing)
    assert out['assigned_code'] is None and out['null_reason']=='missing_required_material'
    assert out['post_review']['status']=='needs_review'
    assert out['result_decision']['review_gaps']==missing['review_gaps']


def test_new_gap_found_by_reviewer_cannot_turn_existing_code_into_null(monkeypatch):
    out,_=run_result(monkeypatch,decision(),{'status':'concern','reason':'Result assumes the unread Annex A contains the exception.'})
    assert out['assigned_code']==2 and out['null_reason'] is None


def test_explicit_null_cannot_be_replaced_by_a_conflicting_field(monkeypatch):
    payload=decision(None);payload.update(assigned_code=2,null_reason='missing_required_material')
    out,_=run_result(monkeypatch,payload)
    assert out['assigned_code'] is None and out['final_code'] is None
    assert out['result_original_output']['assigned_code']==2
    assert 'conflicting_codes' in {i['kind'] for i in out['post_review']['issues']}


def test_runtime_failure_is_fact_not_ordinary_partial_retrieval(monkeypatch):
    out,prompts=run_result(monkeypatch,decision(),facts={'search_status':{'failed_query_count':1}})
    assert out['assigned_code']==2 and out['post_review']['status']=='needs_review'
    assert 'retrieval_failure' in prompts[0]


def test_known_risk_wins_over_incomplete_review(monkeypatch):
    payload=decision();payload['citations'][0]['chunk_id']='missing'
    out,_=run_result(monkeypatch,payload,fail=True)
    assert out['post_review']['status']=='needs_review'
    assert out['post_review']['incomplete_reasons']
    assert out['assigned_code']==2


def test_no_candidates_still_calls_result_and_keeps_its_null_reason(monkeypatch):
    _,_,task=fixture()
    def reply(role,prompt):
        if role=='Input Decomposer':return task.model_dump()
        if role=='Result Aggregator':
            return {'final_code':None,'null_reason':'no_relevant_evidence',
                    'synthesis_reasoning':'No relevant originals were supplied.', 'citations':[], 'review_gaps':[]}
        if role=='Result Reasoning Reviewer': return {'status':'no_concern','reason':'Null follows the empty evidence input.'}
        raise AssertionError(role)
    calls,_=install(monkeypatch,reply)
    class Context(EvidenceContext):
        def search(self,*a,**kw):return []
    class Rag:
        indexed_docs=[]
        def set_hybrid_alpha(self,value):pass
        def query(self,*a,**kw):return []
    monkeypatch.setattr(workflow,'EvidenceContext',Context)
    out=workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question,global_model='fixture')
    assert out['success'],out.get('error')
    assert out['stages']['result']['status']=='done'
    assert out['null_reason']=='no_relevant_evidence' and out['assigned_code'] is None
    assert [c['role'] for c in calls].count('Result Aggregator')==1
    assert out['post_review']['status']=='trusted'


def test_saved_paperless_result_replay_preserves_original_decision(monkeypatch):
    history=Path('/Users/wangyin/Documents/Research/agent_for_policy/1127version/data/databases/6388c5e8/query_history.json')
    if not history.exists():pytest.skip('Optional local historical replay')
    record=next(r for r in json.loads(history.read_text()) if r['query_id']=='f1ddf5bf0297')
    work=record['workflow_output']; result=work['stages']['result']['output']
    raw=json.loads(result['raw_model_output'])
    out,_=run_result(monkeypatch,raw,{'status':'no_concern','reason':'The Result inference is supported.',
        'absence_scope_ids':['outline:b835dd5d3ebd:16']},chunks=work['stages']['relevance']['output']['best_chunks'],
        task_override=module.DecomposeResult(**work['stages']['decompose']['output']))
    assert out['assigned_code']==2 and out['result_original_output']==raw
    assert out['code_explanation']==raw['synthesis_reasoning']
    assert not out['code_withheld'] and out['post_review']['status']=='trusted'
