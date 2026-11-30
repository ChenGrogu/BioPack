from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from budget_model import ExperimentModel
from biopack.packaging.model import Model
from biopack.common import BioPackError,read_json


def config():return dict(provider='codex',model='gpt-6-astra',max_calls=3,max_total_input_tokens=100,max_total_output_tokens=20,max_wall_seconds=60,timeout_seconds=360)


def test_observed_overshoot_is_rejected_not_hidden(tmp_path,monkeypatch):
    def fake(self,*args):
        assert self.config['timeout_seconds']<=60
        self.usage['calls'].append(dict(status='passed',usage=dict(input_tokens=80,cached_input_tokens=50,output_tokens=11)))
        return {'ok':True}
    monkeypatch.setattr(Model,'ask',fake);m=ExperimentModel(config(),tmp_path)
    assert m.ask('one',{}, {})=={'ok':True}
    assert m.totals()['input_tokens']==80
    with pytest.raises(BioPackError,match='exceeded'):m.ask('two',{}, {})
    r=read_json(tmp_path/'experiment-budget.json');assert r['observed']['input_tokens']==160
    with pytest.raises(BioPackError,match='threshold'):m.ask('three',{}, {})
    assert m.totals()['calls']==2


def test_unknown_usage_does_not_become_zero_cost(tmp_path,monkeypatch):
    def fake(self,*args):self.usage['calls'].append({'status':'passed','usage':None});return {}
    monkeypatch.setattr(Model,'ask',fake);m=ExperimentModel(config(),tmp_path)
    with pytest.raises(BioPackError) as e:m.ask('one',{}, {})
    assert e.value.code=='E_MODEL_USAGE_UNKNOWN'
    assert m.budget['monetary_cost'] is None
    with pytest.raises(BioPackError):m.ask('two',{}, {})
    assert len(m.usage['calls'])==1


def test_resume_cannot_increase_budget(tmp_path):
    ExperimentModel(config(),tmp_path)
    with pytest.raises(BioPackError,match='changed'):ExperimentModel(dict(config(),max_calls=9),tmp_path)


def test_wall_expiration_stops_before_provider(tmp_path):
    m=ExperimentModel(config(),tmp_path);m.budget['started_unix']-=61
    with pytest.raises(BioPackError,match='wall'):m.ask('one',{}, {})
    assert not m.usage['calls']
