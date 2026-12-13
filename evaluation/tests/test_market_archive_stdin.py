import hashlib
import json
import pytest
from biopack.market import archive_transport


def archive(tmp_path):
    data=b'\x00\xff\r\n'+bytes(range(256))*10
    path=tmp_path/'image.oci.tar';path.write_bytes(data)
    return {'archive':str(path),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)},data


def test_binary_stdin_uses_verified_bytes(tmp_path,monkeypatch):
    receipt,data=archive(tmp_path);calls=[]
    def command(argv,log,record,**kwargs):
        calls.append((argv,kwargs['stdin'].read(),record))
    monkeypatch.setattr(archive_transport,'run_command',command)
    result=archive_transport.load_archive(receipt,tmp_path/'load')
    assert result['status']=='passed'
    assert calls[0][0]==['docker','load'] and calls[0][1]==data
    assert calls[0][2]['stdin_sha256']==receipt['sha256']


@pytest.mark.parametrize('field,value',[('sha256','0'*64),('bytes',1)])
def test_changed_archive_never_reaches_docker(tmp_path,monkeypatch,field,value):
    receipt,_=archive(tmp_path);receipt[field]=value
    def forbidden(*args,**kwargs):pytest.fail('Invalid archive reached runtime')
    monkeypatch.setattr(archive_transport,'run_command',forbidden)
    with pytest.raises(ValueError):archive_transport.load_archive(receipt,tmp_path/'load')
    assert json.loads((tmp_path/'load/result.json').read_text())['status']=='failed'


def test_runtime_failure_is_retained(tmp_path,monkeypatch):
    receipt,_=archive(tmp_path)
    def fail(*args,**kwargs):raise RuntimeError('Loader rejected the archive')
    monkeypatch.setattr(archive_transport,'run_command',fail)
    with pytest.raises(RuntimeError):archive_transport.load_archive(receipt,tmp_path/'load')
    assert json.loads((tmp_path/'load/result.json').read_text())['status']=='failed'
    with pytest.raises(FileExistsError):archive_transport.load_archive(receipt,tmp_path/'load')
