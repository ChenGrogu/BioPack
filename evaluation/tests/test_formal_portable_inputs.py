"""Software-only checks for pre-freeze path migration, not analysis evidence."""
from pathlib import Path
import copy
import pytest
from biopack.common import read_json,write_json,sha256,BioPackError
from evaluation import formal_heldout_freeze_v2 as packet


def fixture(tmp_path):
    source=tmp_path/'original';source.mkdir();data=source/'counts.h5ad';data.write_bytes(b'path-transport-unit-test')
    req=dict(protocol_version='1.0.0',contract_id='test/example@1.0.0',
             inputs={'matrix':dict(path=str(data),sha256=sha256(data),scale='raw_counts',unit='fragment')},
             parameters={'n_components':30},execution={'seed':17,'memory_mb':24576})
    write_json(source/'request.json',req)
    return source/'request.json',req


def test_only_paths_change_and_bytes_equal(tmp_path,monkeypatch):
    src,original=fixture(tmp_path);calls=[]
    def validate(request,base):
        calls.append(copy.deepcopy(request))
        assert sha256(base/request['inputs']['matrix']['path'])==original['inputs']['matrix']['sha256']
    monkeypatch.setattr(packet,'validate_inputs',validate)
    path=packet.portable_request(src,tmp_path/'public')
    actual=read_json(path);assert actual['inputs']['matrix']['path']=='inputs/matrix.h5ad'
    changed=copy.deepcopy(actual);changed['inputs']['matrix']['path']=original['inputs']['matrix']['path']
    assert changed==original and len(calls)==1
    assert read_json(path.parent/'path-migration.json')['only_path_fields_changed'] is True
    with pytest.raises(FileExistsError):packet.portable_request(src,tmp_path/'public')


def test_mutated_input_rejected_before_copy(tmp_path,monkeypatch):
    src,original=fixture(tmp_path);Path(original['inputs']['matrix']['path']).write_bytes(b'changed')
    monkeypatch.setattr(packet,'validate_inputs',lambda *args:pytest.fail('Invalid bytes must not reach validation'))
    with pytest.raises(BioPackError,match='Public input changed'):packet.portable_request(src,tmp_path/'public')
    assert not (tmp_path/'public/inputs/matrix.h5ad').exists()


def test_unsafe_role_cannot_escape_packet(tmp_path,monkeypatch):
    src,req=fixture(tmp_path);req['inputs']['../../escaped']=req['inputs'].pop('matrix');write_json(src,req)
    monkeypatch.setattr(packet,'validate_inputs',lambda *args:pytest.fail('Unsafe role must not reach validation'))
    with pytest.raises(BioPackError,match='Unsafe public input role'):packet.portable_request(src,tmp_path/'public')
    assert not (tmp_path/'escaped.h5ad').exists()
