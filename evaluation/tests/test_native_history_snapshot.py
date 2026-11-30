import pytest
from biopack.common import write_json,sha256,BioPackError
from evaluation import pycistopic_development_20261129 as driver


def test_historical_controller_uses_original_verified_snapshot(tmp_path,monkeypatch):
    monkeypatch.setattr(driver,'ROOT',tmp_path)
    source=tmp_path/'biopack/controller.py';source.parent.mkdir();source.write_text('original')
    expected=sha256(source)
    snapshot=tmp_path/'artifacts/native-followup-20261128/frozen-source-snapshot-01';snapshot.mkdir(parents=True)
    (snapshot/'old.py').write_text('original')
    write_json(snapshot/'index.json',{'files':{'controller':dict(original_path=str(source),sha256=expected,archive_path='old.py')}})
    source.write_text('new development implementation')
    driver.verify_native_history({str(source):expected})
    (snapshot/'old.py').write_text('changed archive')
    with pytest.raises(BioPackError,match='snapshot missing or changed'):driver.verify_native_history({str(source):expected})


def test_historical_schema_or_scientific_input_change_cannot_use_source_fallback(tmp_path,monkeypatch):
    monkeypatch.setattr(driver,'ROOT',tmp_path)
    snapshot=tmp_path/'artifacts/native-followup-20261128/frozen-source-snapshot-01';snapshot.mkdir(parents=True)
    write_json(snapshot/'index.json',{'files':{}})
    data=tmp_path/'input.h5ad';data.write_bytes(b'changed fixture')
    with pytest.raises(BioPackError,match='non-controller'):driver.verify_native_history({str(data):'0'*64})
