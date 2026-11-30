import pytest
from biopack.common import read_json,write_json,sha256
from evaluation.pycistopic_development_20261128 import amended_request


def test_amendment_preserves_scientific_fields_and_full_bytes(tmp_path):
    data=tmp_path/'atac.h5ad';data.write_bytes(b'path/receipt fixture, not scientific input')
    original=dict(protocol_version='1.0.0',contract_id='fixture/task@1',inputs={'matrix':{'path':'/inputs/atac.h5ad','sha256':sha256(data),'scale':'binary'}},
        parameters={'n_components':30},execution=dict(seed=17,cpus=4,memory_mb=24576,timeout_seconds=3600,network=False))
    request=tmp_path/'request.json';write_json(request,original)
    result=amended_request(request,tmp_path/'new');updated=read_json(result)
    assert read_json(request)==original and updated['parameters']==original['parameters']
    assert updated['execution']==dict(seed=17,cpus=2,memory_mb=24576,timeout_seconds=7200,network=False)
    assert sha256(result.parent/updated['inputs']['matrix']['path'])==sha256(data)


def test_amendment_rejects_unexpected_seed_or_limits(tmp_path):
    request=tmp_path/'request.json';write_json(request,dict(execution=dict(seed=29,cpus=4,memory_mb=24576,timeout_seconds=3600,network=False)))
    with pytest.raises(Exception,match='Unexpected original'):amended_request(request,tmp_path/'new')


def test_amendment_rejects_changed_input(tmp_path):
    data=tmp_path/'atac.h5ad';data.write_bytes(b'changed')
    request=tmp_path/'request.json';write_json(request,dict(inputs={'matrix':{'path':data.name,'sha256':'0'*64}},
        execution=dict(seed=17,cpus=4,memory_mb=24576,timeout_seconds=3600,network=False)))
    with pytest.raises(Exception,match='source input changed'):amended_request(request,tmp_path/'new')


def test_failed_worker_preserves_operator_job_root_and_records_failure(tmp_path,monkeypatch):
    import contextlib
    import os
    from types import SimpleNamespace
    from evaluation import pycistopic_development_20261128 as driver
    selection=tmp_path/'selection';selection.mkdir();write_json(selection/'lock.json',{'files':{}})
    monkeypatch.setattr(driver,'verify_files',lambda *a:None)
    monkeypatch.setattr(driver,'idle',lambda:None)
    monkeypatch.setattr(driver.shutil,'disk_usage',lambda *a:SimpleNamespace(free=100*1024**3))
    monkeypatch.setattr(driver.process,'runtime_session',contextlib.nullcontext)
    monkeypatch.setattr(driver,'transport_probe',lambda *a:dict(status='passed',fixture=True))
    monkeypatch.setenv('BIOPACK_JOB_ROOT','operator-existing-root')
    def fail(*args):
        assert os.environ['BIOPACK_JOB_ROOT']==str(selection/'runtime-jobs')
        raise RuntimeError('fixture supervisor failure, not a scientific run')
    monkeypatch.setattr(driver,'supervise',fail)
    output=tmp_path/'output';driver.execute(selection,output)
    assert os.environ['BIOPACK_JOB_ROOT']=='operator-existing-root'
    assert read_json(output/'report.json')['status']=='failed_or_interrupted'


def test_transport_failure_stops_before_model_worker(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from evaluation import pycistopic_development_20261128 as driver
    selection=tmp_path/'selection';selection.mkdir();write_json(selection/'lock.json',{'files':{}})
    monkeypatch.setattr(driver,'verify_files',lambda *a:None)
    monkeypatch.setattr(driver,'idle',lambda:None)
    monkeypatch.setattr(driver.shutil,'disk_usage',lambda *a:SimpleNamespace(free=100*1024**3))
    def unavailable(*args):raise RuntimeError('fixture transport unavailable')
    monkeypatch.setattr(driver,'transport_probe',unavailable)
    calls=[];monkeypatch.setattr(driver,'supervise',lambda *args:calls.append(args))
    result=driver.execute(selection,tmp_path/'out')
    assert not calls and result['status']=='failed_or_interrupted'
