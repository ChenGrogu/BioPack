from pathlib import Path
from types import SimpleNamespace
import io
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import native_container as native
from biopack.common import BioPackError


def test_timeout_stops_only_label_owned_container(monkeypatch):
    calls=[];state={}
    def fake(command,**kwargs):
        calls.append(command)
        if command[1]=='run':
            state['token']=command[command.index('--label')+1].split('=',1)[1]
            raise native.process.TimeoutExpired(command,1)
        if command[1]=='inspect':return SimpleNamespace(returncode=0,stdout=json.dumps([{'Config':{'Labels':{'biopack.reference.owner':state['token']}}}]).encode())
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(native.process,'run',fake);record={}
    with pytest.raises(BioPackError) as exc:native.run(['docker','run','--rm','pinned','original'],io.StringIO(),1,record)
    assert exc.value.code=='E_TIMEOUT' and calls[-1][1]=='stop'
    assert calls[-1][-1]==record['container_name'] and record['cleanup']['status']=='stop_requested'


def test_timeout_never_stops_container_with_wrong_ownership(monkeypatch):
    calls=[]
    def fake(command,**kwargs):
        calls.append(command)
        if command[1]=='run':raise native.process.TimeoutExpired(command,1)
        return SimpleNamespace(returncode=0,stdout=json.dumps([{'Config':{'Labels':{'biopack.reference.owner':'someone-else'}}}]).encode())
    monkeypatch.setattr(native.process,'run',fake);record={}
    with pytest.raises(BioPackError):native.run(['docker','run','--rm','pinned'],io.StringIO(),1,record)
    assert len(calls)==2 and record['cleanup']['code']=='E_OWNERSHIP'


def test_completed_reference_does_not_stop_unrelated_work(monkeypatch):
    calls=[]
    monkeypatch.setattr(native.process,'run',lambda command,**kwargs:(calls.append(command) or SimpleNamespace(returncode=0)))
    record={};r=native.run(['docker','run','--rm','pinned'],io.StringIO(),5,record)
    assert r.returncode==0 and len(calls)==1 and record['cleanup'] is None
