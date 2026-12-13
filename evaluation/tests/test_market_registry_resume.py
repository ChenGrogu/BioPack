import hashlib
import httpx
import pytest
from biopack.market.registry import fetch_blob


def test_resume_rechecks_entire_blob_and_retains_prior_partial(tmp_path):
    data=b'original layer bytes';key=hashlib.sha256(data).hexdigest()
    old=tmp_path/'old';old.mkdir();(old/(key+'.partial')).write_bytes(data[:8])
    seen=[]
    def handler(request):
        seen.append(request.headers['range'])
        return httpx.Response(206,headers={'Content-Range':f'bytes 8-{len(data)-1}/{len(data)}'},content=data[8:])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        target=tmp_path/key;fetch_blob(client,'https://registry.test/blob',{},
            {'digest':'sha256:'+key,'size':len(data)},target,[],lambda:None,old)
    assert target.read_bytes()==data and seen==['bytes=8-']
    assert (old/(key+'.partial')).read_bytes()==data[:8]


def test_server_ignoring_range_restarts_without_appending(tmp_path):
    data=b'abcde';key=hashlib.sha256(data).hexdigest();target=tmp_path/key
    target.with_suffix('.partial').write_bytes(b'ab')
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,content=data))) as c:
        fetch_blob(c,'https://registry.test/blob',{}, {'digest':'sha256:'+key,'size':5},target,[],lambda:None)
    assert target.read_bytes()==data


def test_resume_rejects_wrong_range_and_corrupt_completed_bytes(tmp_path):
    data=b'abcde';key=hashlib.sha256(data).hexdigest();target=tmp_path/key
    target.with_suffix('.partial').write_bytes(b'ab')
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(206,headers={'Content-Range':'bytes 0-4/5'},content=b'xyz'))) as c:
        with pytest.raises(ValueError,match='range mismatch'):
            fetch_blob(c,'https://registry.test/blob',{}, {'digest':'sha256:'+key,'size':5},target,[],lambda:None)
    target.with_suffix('.partial').write_bytes(b'zzzzz')
    with httpx.Client(transport=httpx.MockTransport(lambda r:pytest.fail('should verify existing complete partial'))) as c:
        with pytest.raises(ValueError,match='checksum mismatch'):
            fetch_blob(c,'https://registry.test/blob',{}, {'digest':'sha256:'+key,'size':5},target,[],lambda:None)
    assert not target.exists()


def test_interrupted_stream_retries_remaining_bytes(tmp_path,monkeypatch):
    data=b'a'*(1024*1024)+b'last';key=hashlib.sha256(data).hexdigest();calls=[]
    class Broken(httpx.SyncByteStream):
        def __iter__(self):
            yield data[:1024*1024]
            raise httpx.RemoteProtocolError('connection closed')
    def handler(request):
        calls.append(request.headers.get('range'))
        if len(calls)==1:return httpx.Response(200,stream=Broken())
        return httpx.Response(206,headers={'Content-Range':f'bytes 1048576-{len(data)-1}/{len(data)}'},content=b'last')
    monkeypatch.setattr('biopack.market.registry.time.sleep',lambda n:None)
    events=[]
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        fetch_blob(c,'https://registry.test/blob',{}, {'digest':'sha256:'+key,'size':len(data)},tmp_path/key,events,lambda:None)
    assert calls==[None,'bytes=1048576-']
    assert (tmp_path/key).read_bytes()==data
    assert [e['status'] for e in events]==['network_failed','downloaded']


def test_expired_anonymous_registry_authorization_refreshes_without_logging_token(tmp_path,monkeypatch):
    data=b'payload';key=hashlib.sha256(data).hexdigest();headers={'Authorization':'Bearer old-test-value'};calls=[]
    def handler(request):
        if request.headers['Authorization'].endswith('old-test-value'):return httpx.Response(401)
        return httpx.Response(200,content=data)
    def refresh(force):
        calls.append(force)
        if force:headers['Authorization']='Bearer refreshed-test-value'
    monkeypatch.setattr('biopack.market.registry.time.sleep',lambda n:None)
    events=[]
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        fetch_blob(c,'https://registry.test/blob',headers,{'digest':'sha256:'+key,'size':len(data)},
            tmp_path/key,events,lambda:None,refresh_auth=refresh)
    assert calls==[False,True,False]
    assert (tmp_path/key).read_bytes()==data
    assert 'test-value' not in str(events) and events[0]['anonymous_authorization_refreshed']
