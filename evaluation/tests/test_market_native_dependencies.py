import importlib.metadata
import json
from pathlib import Path
import shutil,sys
from types import SimpleNamespace
import pytest
from biopack.market.install import PROBE,python_recipe


def test_declared_native_dependency_prevents_python_only_success(monkeypatch):
    monkeypatch.setattr(Path,'read_text',lambda *a,**k:json.dumps(['bedtools']))
    monkeypatch.setattr(shutil,'which',lambda name:None)
    monkeypatch.setattr(sys,'argv',['probe.py','example','1.0'])
    with pytest.raises(RuntimeError,match='Declared native dependency unavailable: bedtools'):
        exec(compile(PROBE,'probe.py','exec'),{})


def test_native_paths_are_recorded_with_python_inventory(monkeypatch,capsys):
    monkeypatch.setattr(Path,'read_text',lambda *a,**k:json.dumps(['bedtools']))
    monkeypatch.setattr(shutil,'which',lambda name:'/usr/bin/bedtools')
    monkeypatch.setattr(sys,'argv',['probe.py','example','1.0'])
    distribution=SimpleNamespace(version='1.0',metadata={'Name':'example'},entry_points=[],read_text=lambda name:'example')
    monkeypatch.setattr(importlib.metadata,'distribution',lambda name:distribution)
    monkeypatch.setattr(importlib.metadata,'distributions',lambda:[])
    monkeypatch.setattr(importlib,'import_module',lambda name:SimpleNamespace())
    exec(compile(PROBE,'probe.py','exec'),{})
    assert json.loads(capsys.readouterr().out)['native_tools']=={'bedtools':'/usr/bin/bedtools'}


@pytest.mark.parametrize('requirements',[['bedtools;echo x'],['/host/tool'],['bedtools\n'],[''],None])
def test_native_dependency_names_reject_commands_and_paths(requirements):
    s={'source':{'package':'example','selected_version':'1.0','installer':'pypi','system_requirements':requirements}}
    with pytest.raises(ValueError,match='Native dependencies'):python_recipe(s,'base:fixed')
