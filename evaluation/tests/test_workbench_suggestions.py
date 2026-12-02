"""Planning failures from the clean PDF session; no scientific success claims."""
import copy
import json
import pytest
from biopack.common import BioPackError, read_json, write_json
from biopack.workbench.suggestions import check_suggestions


def context():
    return {'records':[{'id':c*32,'version':1,'kind':k,'body':{}}
            for c,k in [('a','paper'),('b','repository'),('c','message'),('d','request'),('e','input')]],
            'calls':[{'job_id':'f'*32}]}


def proposal(**changes):
    args={'source_refs':[{'id':'a'*32,'version':1},{'id':'b'*32,'version':1}],
          'goal':'Inspect original workflows',**changes}
    return {'answer':'Inspect sources first','suggestions':[{'tool':'source_discover',
            'arguments_json':json.dumps(args),'reason':'Need repository evidence'}]}


@pytest.mark.parametrize('changes,match',[
    ({'request_refs':[{'id':'c'*32,'version':1}]},'received message'),
    ({'source_refs':[{'id':'a'*32,'version':2}]},'ID/version'),
    ({'data_refs':[{'id':'b'*32,'version':1}]},'received repository'),
    ({'previous_job_id':'0'*32},'job is absent'),
    ({'interfaces':{}},'Invalid interface version'),
])
def test_invalid_suggestion_is_not_runnable(changes,match):
    with pytest.raises(BioPackError,match=match):check_suggestions(proposal(**changes),context())


def test_source_only_plan_uses_real_defaults_without_fabricating_inputs():
    checked=check_suggestions(proposal(),context())
    args=json.loads(checked['suggestions'][0]['arguments_json'])
    assert args['request_refs']==[] and args['data_refs']==[]
    assert args['interfaces']=={'version':'1.0.0','mode':'auto','contracts':[]}


@pytest.mark.parametrize('recover',[True,False])
def test_feedback_preserves_rejected_plan_and_never_submits(tmp_path,monkeypatch,recover):
    from biopack.workbench import planner
    tmp_path.joinpath('agent.yaml').write_text('model:\n  provider: codex\n')
    write_json(tmp_path/'context.json',context())
    invalid=proposal(request_refs=[{'id':'c'*32,'version':1}],interfaces={})
    seen=[]
    def ask(self,purpose,payload,schema):
        seen.append(copy.deepcopy(payload))
        return copy.deepcopy(proposal() if recover and len(seen)>1 else invalid)
    monkeypatch.setattr(planner.Model,'ask',ask)
    if recover:
        result=planner.plan(tmp_path)
        assert result['status']=='passed' and len(seen)==2
        assert read_json(tmp_path/'plan-check-02.json')['status']=='passed'
        assert read_json(tmp_path/'output/plan.json')['suggestions']
    else:
        with pytest.raises(BioPackError,match='No executable suggestion'):planner.plan(tmp_path)
        assert len(seen)==3 and not (tmp_path/'output/plan.json').exists()
    assert read_json(tmp_path/'plan-check-01.json')['plan']==invalid
    assert seen[1]['validation_error']['code']=='E_TOOL_ARGUMENT'
    assert not (tmp_path/'job.json').exists()
