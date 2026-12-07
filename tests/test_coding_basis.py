"""1129 review policy supersedes the archived 1127 code-withholding contract."""
from copy import deepcopy
import json
from types import SimpleNamespace
import pytest
from schema_to_workforce.rag.coding_basis import (
    apply_basis_policy, assess_basis, combine_review, fixed_checks, published_code, _read_verdict,
)


@pytest.mark.parametrize('risks,complete,logic,expected', [
    (False,True,'no_concern','trusted'),(True,True,'no_concern','needs_review'),
    (False,True,'concern','needs_review'),(True,False,'unable_to_assess','needs_review'),
    (False,False,'no_concern','incomplete'),(False,True,'unable_to_assess','incomplete'),
])
def test_review_aggregation_respects_known_facts_and_completion(risks,complete,logic,expected):
    fixed={'issues':[{'kind':'unknown_source','message':'Missing source'}] if risks else [],
           'errors':[] if complete else ['Inspection failed']}
    result=combine_review(fixed,{'status':logic,'reason':'Specific inference assessment'})
    assert result['status']==expected
    if risks:assert result['issues'][0]['kind']=='unknown_source'


@pytest.mark.parametrize('code',[None,0,1,2,'99',''])
@pytest.mark.parametrize('status',['trusted','needs_review','incomplete'])
def test_appending_review_cannot_change_any_original_decision_field(code,status):
    result={'assigned_code':code,'final_code':code,'answer':'Exact original answer',
            'code_explanation':'Exact original explanation','synthesis_reasoning':'Original reasoning',
            'null_reason':'missing_required_material' if code is None else None,
            'result_decision':{'code':code,'reason':'Original reasoning'}}
    before=deepcopy(result)
    apply_basis_policy(result,{'status':status,'issues':[],'incomplete_reasons':[]})
    for key,value in before.items():assert result[key]==value
    assert not result['code_withheld']


def test_explicit_null_never_falls_back_to_compatibility_suggestion():
    assert published_code({'result_decision':{'code':None},'assigned_code':'2','model_proposed_code':'2'}) is None
    assert published_code({'result_decision':{'code':2},'assigned_code':None,'code_withheld':True})=='2'


def test_no_reviewer_instruction_or_extra_field_can_return_a_replacement_code():
    value=_read_verdict(json.dumps({'status':'concern','reason':'The inference omits the stated exception.',
        'final_code':0,'claims':[{'invented':'text'}],'absence_scope_ids':['whole']}))
    assert value['status']=='concern' and 'final_code' not in value
    assert set(value['ignored_fields'])=={'final_code','claims','absence_scope_ids'}


def test_legacy_verifier_status_does_not_certify_or_withdraw_result():
    value=_read_verdict('{"status":"supported","reason":"legacy"}')
    assert value['status']=='unable_to_assess'


def test_budget_failure_keeps_full_sources_and_result_without_calling_reviewer():
    original={'id':'a','content':'ORIGINAL BEGIN '+('x '*10000)+' FOOTNOTE END','metadata':{}}
    candidate={'final_code':2,'synthesis_reasoning':'Result original argument.',
               'citations':[{'chunk_id':'a','role':'support'}]}
    before=deepcopy((original,candidate));calls=[]
    agent=SimpleNamespace(step=lambda prompt:calls.append(prompt))
    review=assess_basis(candidate,[original],{'coding_scheme':[{'code':'2'}]}, {},
                        SimpleNamespace(evidence_input_budget=100),lambda *a:agent)
    assert review['status']=='incomplete' and not calls
    assert (original,candidate)==before
    apply_basis_policy(candidate,review)
    assert candidate['final_code']==2 and candidate['synthesis_reasoning']==before[1]['synthesis_reasoning']


def test_optional_missing_reference_is_only_an_availability_fact():
    chunk={'id':'a','content':'The Parties shall protect consumers.','metadata':{
        'scope_references':[{'required':True,'target_node_id':'missing','status':'unresolved'}]}}
    fixed=fixed_checks({'final_code':2,'synthesis_reasoning':'Actual main rule supports the code.',
        'citations':[{'chunk_id':'a','role':'support'}]},[chunk])
    assert not fixed['issues'] and fixed['complete']


def test_concrete_missing_material_is_not_swallowed_by_general_partial_coverage_policy():
    candidate={'final_code':None,'null_reason':'missing_required_material',
        'synthesis_reasoning':'Need Annex A to identify the actual obligation.',
        'review_gaps':[{'missing_material':'Annex A','why_material':'It specifies the operative rule.',
                        'target_node_id':'annex-a'}]}
    fixed=fixed_checks(candidate,[{'id':'a','content':'See Annex A.','metadata':{}}])
    assert fixed['observations'][0]['target_available'] is False
    assert fixed['issues'][0]['kind']=='result_declared_gap'
