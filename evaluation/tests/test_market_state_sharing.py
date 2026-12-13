import json
from pathlib import Path
import pytest
from biopack.market import oci


def test_longer_transient_read_lock_preserves_record(tmp_path,monkeypatch):
    target=tmp_path/'worker.json';target.write_text('{"status":"running"}')
    original=Path.read_text;calls=[];delays=[]
    def locked(path,*args,**kwargs):
        calls.append(path)
        if len(calls)<=8:raise PermissionError('Sharing violation')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',locked)
    monkeypatch.setattr(oci.time,'sleep',delays.append)
    assert oci.read_json(target)=={'status':'running'}
    assert len(calls)==9 and len(delays)==8
    assert all(0<n<=1 for n in delays)


def test_persistent_read_lock_remains_an_error(tmp_path,monkeypatch):
    calls=[]
    def locked(*args,**kwargs):
        calls.append(1);raise PermissionError('Access denied')
    monkeypatch.setattr(Path,'read_text',locked)
    monkeypatch.setattr(oci.time,'sleep',lambda n:None)
    with pytest.raises(PermissionError):oci.read_json(tmp_path/'worker.json')
    assert len(calls)==oci.STATE_IO_ATTEMPTS


def test_atomic_write_failure_preserves_old_record_and_new_evidence(tmp_path,monkeypatch):
    target=tmp_path/'worker.json';target.write_text('{"status":"running"}')
    def locked(*args,**kwargs):raise PermissionError('Access denied')
    monkeypatch.setattr(Path,'replace',locked)
    monkeypatch.setattr(oci.time,'sleep',lambda n:None)
    with pytest.raises(PermissionError):oci.write_json(target,{'status':'finished'})
    assert json.loads(target.read_text())=={'status':'running'}
    pending=list(tmp_path.glob('worker.json.*.tmp'))
    assert len(pending)==1 and json.loads(pending[0].read_text())=={'status':'finished'}


def test_missing_or_corrupt_state_is_not_retried(tmp_path,monkeypatch):
    waits=[];monkeypatch.setattr(oci.time,'sleep',waits.append)
    target=tmp_path/'worker.json'
    with pytest.raises(FileNotFoundError):oci.read_json(target)
    target.write_text('{')
    with pytest.raises(json.JSONDecodeError):oci.read_json(target)
    assert waits==[]
