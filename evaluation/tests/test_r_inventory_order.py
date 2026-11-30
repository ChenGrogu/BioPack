"""Regression for a real shadowed Seurat installation; no scientific claim."""
import json
from types import SimpleNamespace
import subprocess
import shutil
from biopack.packaging.environments import r_inventory_rows, inventory_code, compare


def test_library_precedence_rejects_wrong_environment():
    rows = 'Seurat\t4.3.0.1\t/opt/compat\nSeurat\t5.2.1\t/usr/local/lib/R/site-library\n'
    measured = r_inventory_rows(rows)
    assert measured['r_packages'] == {'Seurat': '4.3.0.1'}
    assert measured['r_package_locations']['Seurat'] == '/opt/compat'
    assert measured['r_shadowed_packages']['Seurat'][0]['version'] == '5.2.1'
    record = {'image_id': 'sha256:'+'a'*64, 'inventory': measured, 'bindings': [], 'target': {}}
    assert compare(record, {'r_packages':['Seurat==5.2.1']})['status'] == 'incompatible'
    assert compare(record, {'r_packages':['Seurat==4.3.0.1']})['status'] == 'compatible_environment'


def test_standalone_payload_uses_same_parser(monkeypatch, capsys):
    def run(args, **kwargs):
        assert 'for (lib in .libPaths())' in args[-1]
        return SimpleNamespace(returncode=0, stdout='Seurat\t5.2.1\t/usr/local/lib/R/site-library\nSeurat\t4.3.0.1\t/opt/compat\n')
    monkeypatch.setattr(shutil, 'which', lambda name: name if name=='Rscript' else None)
    monkeypatch.setattr(subprocess, 'run', run)
    exec(compile(inventory_code(), '<inventory>', 'exec'), {})
    result = json.loads(capsys.readouterr().out)
    assert result['r_packages']['Seurat'] == '5.2.1'
    assert result['r_shadowed_packages']['Seurat'][0]['library'] == '/opt/compat'


def test_r_unavailable_is_not_an_installed_version(monkeypatch, capsys):
    monkeypatch.setattr(shutil, 'which', lambda name: None)
    exec(compile(inventory_code(), '<inventory>', 'exec'), {})
    result = json.loads(capsys.readouterr().out)
    assert result['r_packages'] == result['r_package_locations'] == result['r_shadowed_packages'] == {}
    assert result['coverage']['r'] == 'unavailable'
