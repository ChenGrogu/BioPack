from copy import deepcopy
import pytest
from biopack.common import BioPackError
from evaluation import prospective_interfaces_20261129 as module


def test_expected_interface_reference_and_hidden_fields_are_not_sent(monkeypatch):
    monkeypatch.setattr(module,'public_catalogue',lambda:[{'contract_id':'public/a@1','scope':'A'},{'contract_id':'public/b@1','scope':'B'}])
    monkeypatch.setattr(module,'validate_evidence',lambda e,s:None)
    cap={'capability_id':'native_mode','status':'matched','contract_id':'public/b@1','source_ids':['source'],'evidence':[],'rationale':'native mode'}
    class Model:
        def ask(self,purpose,payload,schema):
            assert set(payload)=={'instruction','goal','target','catalogue','sources'}
            assert 'hidden-canary' not in str(payload)
            assert len(payload['catalogue'])==2
            return deepcopy(cap)
    case={'goal':'public question','target':{'offline':True},'contract_id':'hidden-canary',
        'references':['hidden-canary'],'comparator':'hidden-canary','requests':['hidden-canary']}
    assert module.generic_plan(Model(),{'sources':[{'source_id':'source'}]},case,lambda _:[])==cap


def test_generic_selection_rejects_unsafe_identifier(monkeypatch):
    monkeypatch.setattr(module,'public_catalogue',lambda:[])
    class Model:
        def ask(self,*args):return {'capability_id':'../outside'}
    with pytest.raises(BioPackError) as error:
        module.generic_plan(Model(),{'sources':[]},{'goal':'classify','target':{}},lambda _:[])
    assert error.value.code=='E_ID'


def test_priority_does_not_cherry_pick_expected_answer_from_other_usage():
    wrong={'capability_id':'first','status':'matched','contract_id':'wrong@1'}
    correct={'capability_id':'later','status':'matched','contract_id':'expected@1'}
    result=module.prioritized_capability({'usages':[{'capability_ids':['first']},{'capability_ids':['later']}],
        'capabilities':[correct,wrong]})
    assert result is wrong


@pytest.mark.parametrize('payload',[
    {'usages':[],'capabilities':[]},
    {'usages':[{'capability_ids':['a','b']}],'capabilities':[{'capability_id':'a','status':'matched'},{'capability_id':'b','status':'matched'}]},
    {'usages':[{'capability_ids':['a']}],'capabilities':[{'capability_id':'a','status':'incompatible_profile'}]},
])
def test_missing_ambiguous_or_rejected_primary_workflow_is_not_selected(payload):
    with pytest.raises(BioPackError):module.prioritized_capability(payload)
