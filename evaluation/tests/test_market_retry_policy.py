import pytest
from biopack.market.oci import write_json,digest
from biopack.market.retry_policy import changed_base

ID='a'*20
OLD='sha256:'+'b'*64
NEW='sha256:'+'c'*64


def prior(root,status='failed',base=OLD,variant='default',attempt='001'):
    identity=ID if variant=='default' else ID+'--'+variant
    p=root/'installations'/identity/attempt/'attempt.json'
    write_json(p,{'status':status,'base_image_id':base})
    return p


def test_changed_measured_base_retains_old_failure_evidence(tmp_path):
    p=prior(tmp_path);before=p.read_bytes()
    result=changed_base(tmp_path,ID,NEW)
    assert result['previous_attempt']==str(p)
    assert result['previous_attempt_sha256']==digest(p)
    assert result['selected_base_image_id']==NEW
    assert p.read_bytes()==before


@pytest.mark.parametrize('status',['running','installation_checked','cancelled'])
def test_other_statuses_never_trigger_retry(tmp_path,status):
    prior(tmp_path,status)
    assert changed_base(tmp_path,ID,NEW) is None


def test_same_base_or_mutable_alias_does_not_retry(tmp_path):
    prior(tmp_path)
    assert changed_base(tmp_path,ID,OLD) is None
    assert changed_base(tmp_path,ID,'biopack/base:latest') is None


def test_missing_prior_base_is_not_inferred(tmp_path):
    prior(tmp_path,base='')
    assert changed_base(tmp_path,ID,NEW) is None


def test_latest_attempt_and_gpu_variant_are_independent(tmp_path):
    prior(tmp_path)
    prior(tmp_path,status='installation_checked',attempt='002')
    assert changed_base(tmp_path,ID,NEW) is None
    assert changed_base(tmp_path,ID,NEW,'torch160-cu101') is None
    prior(tmp_path,variant='torch160-cu101')
    assert changed_base(tmp_path,ID,NEW,'torch160-cu101')['previous_base_image_id']==OLD


def test_invalid_identity_cannot_escape_attempt_directory(tmp_path):
    with pytest.raises(ValueError):changed_base(tmp_path,'../outside',NEW)
    with pytest.raises(ValueError):changed_base(tmp_path,ID,NEW,'../outside')


def test_cpu_queue_records_decision_and_dispatches_new_attempt(tmp_path,monkeypatch):
    from biopack.market import install
    prior(tmp_path);calls=[]
    def fake(root,software,base,retry=False):
        calls.append((base,retry));return {'attempt':'new-attempt','status':'failed'}
    monkeypatch.setattr(install,'install_one',fake)
    source={'installer':'pypi','requirements':['torch==1.6.0']}
    item={'software_id':ID,'source':source,'methods':[{'name':'Example'}]}
    bases={'3.11':NEW}
    first=install.batch_parallel(tmp_path,bases,1,software=[item],retry_changed_base=True)
    assert calls==[(NEW,True)]
    assert first['retry_decisions'][0]['previous_base_image_id']==OLD
    calls.clear()
    second=install.batch_parallel(tmp_path,bases,1,software=[item])
    assert calls==[(NEW,False)]
    assert 'retry_decisions' not in second


def test_gpu_queue_keeps_explicit_variant_in_retry_evidence(tmp_path,monkeypatch):
    from biopack.market import gpu,install
    variant='torch160-cu101';prior(tmp_path,variant=variant);calls=[]
    item={'software_id':ID,'source':{'requirements':['torch==1.6.0']},'methods':[{'name':'Example'}]}
    monkeypatch.setattr(gpu,'plan',lambda root:{'software_candidates':[item]})
    def fake(root,software,base,retry=False,variant=None,gpu=False):
        calls.append((base,retry,variant,gpu));return {'attempt':'new-gpu-attempt','status':'failed','gpu_execution':'not_run'}
    monkeypatch.setattr(install,'install_one',fake)
    bases={'variant_by_image':{NEW:variant},'families':[
        {'python':'3.11','image':NEW,'pins':{'torch':'1.6.0'},'requires_any':['torch']}]}
    gpu.batch(tmp_path,bases,retry_changed_base=True)
    assert calls==[(NEW,True,variant,True)]
