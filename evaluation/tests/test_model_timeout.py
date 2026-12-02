"""A model transport timeout must not be reported as a repository/build failure."""
import subprocess
import pytest
from biopack.common import BioPackError,read_json
from biopack.packaging import model


def test_codex_timeout_is_explicit_and_preserves_attempt(tmp_path,monkeypatch):
    events=[]
    class Hung:
        def __init__(self,*args,**kwargs):events.append('started')
        def communicate(self,*args,**kwargs):
            raise subprocess.TimeoutExpired(['private/controller/path/codex','private-output-path'],30)
        def kill(self):events.append('killed')
        def wait(self):events.append('waited')
    monkeypatch.setattr(model.shutil,'which',lambda x:'test-codex')
    monkeypatch.setattr(model.subprocess,'Popen',Hung)
    m=model.Model({'provider':'codex','model':'configured-model','timeout_seconds':30},tmp_path)
    with pytest.raises(BioPackError) as raised:m.ask('dependency-plan',{'evidence':'source'}, {'type':'object'})
    assert raised.value.code=='E_MODEL_TIMEOUT'
    assert '30 seconds' in str(raised.value) and 'private/controller' not in str(raised.value)
    assert events==['started','killed','waited'] # no implicit retry or duplicate submission
    usage=read_json(tmp_path/'usage.json')['calls']
    assert len(usage)==1 and usage[0]['status']=='failed'
    assert usage[0]['error']['code']=='E_MODEL_TIMEOUT' and usage[0]['elapsed_seconds']>=0
    assert (tmp_path/'000-dependency-plan/prompt.txt').is_file()
    assert not (tmp_path/'000-dependency-plan/response.json').exists()
