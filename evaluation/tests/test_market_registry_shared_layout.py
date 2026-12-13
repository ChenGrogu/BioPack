import hashlib
import json
import os
import tarfile

import httpx
import pytest

from biopack.market import registry


def registry_server(monkeypatch, duplicate=False):
    config=b'{"architecture":"amd64","os":"linux"}'
    layer=b'opaque checked layer bytes'
    blobs={hashlib.sha256(v).hexdigest():v for v in [config,layer]}
    def descriptor(data, kind):
        return {'mediaType':kind,'size':len(data),'digest':'sha256:'+hashlib.sha256(data).hexdigest()}
    layer_d=descriptor(layer,'application/vnd.oci.image.layer.v1.tar+gzip')
    manifest=json.dumps({'schemaVersion':2,'mediaType':'application/vnd.oci.image.manifest.v1+json',
        'config':descriptor(config,'application/vnd.oci.image.config.v1+json'),
        'layers':[layer_d]* (2 if duplicate else 1)}).encode()
    identity='sha256:'+hashlib.sha256(manifest).hexdigest();calls=[]
    def handler(request):
        calls.append(request.url.path)
        if request.url.host=='auth.docker.io':return httpx.Response(200,json={'token':'anonymous-transient-test-token'})
        if '/manifests/' in request.url.path:
            return httpx.Response(200,content=manifest,headers={'Content-Type':'application/vnd.oci.image.manifest.v1+json','Docker-Content-Digest':identity})
        key=request.url.path.rsplit(':',1)[-1]
        return httpx.Response(200,content=blobs[key])
    client=httpx.Client
    monkeypatch.setattr(registry.httpx,'Client',lambda **kwargs:client(transport=httpx.MockTransport(handler),**kwargs))
    return identity,blobs,calls


def test_source_layout_reuses_shared_bytes_without_archive(monkeypatch,tmp_path):
    expected,blobs,calls=registry_server(monkeypatch)
    shared=tmp_path/'shared'
    first=registry.public_image('author/method','one',tmp_path/'first',shared_blob_root=shared,
                                expected_digest=expected,materialize_archive=False)
    count=len([x for x in calls if '/blobs/' in x])
    second=registry.public_image('author/method','two',tmp_path/'second',shared_blob_root=shared,
                                 expected_digest=expected,materialize_archive=False)
    assert first['archive'] is None and first['sha256'] is None
    assert second['selected_descriptor']['digest']==expected
    assert not (tmp_path/'first/image.oci.tar').exists()
    assert len([x for x in calls if '/blobs/' in x])==count==len(blobs)
    for key in blobs:
        assert os.path.samefile(shared/key,tmp_path/'first/blobs/sha256'/key)
        assert os.path.samefile(shared/key,tmp_path/'second/blobs/sha256'/key)
    for path in tmp_path.rglob('*.json'):
        assert 'anonymous-transient-test-token' not in path.read_text()


def test_pinned_manifest_mismatch_rejected_before_layers(monkeypatch,tmp_path):
    _,_,calls=registry_server(monkeypatch)
    with pytest.raises(ValueError,match='pinned selected manifest'):
        registry.public_image('author/method','one',tmp_path/'first',expected_digest='sha256:'+'0'*64)
    assert not any('/blobs/' in path for path in calls)


def test_corrupt_shared_blob_rejected_without_replacing_evidence(monkeypatch,tmp_path):
    expected,blobs,_=registry_server(monkeypatch)
    shared=tmp_path/'shared';shared.mkdir();key=next(iter(blobs));(shared/key).write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='Shared source blob is corrupt'):
        registry.public_image('author/method','one',tmp_path/'first',shared_blob_root=shared,expected_digest=expected)
    assert (shared/key).read_bytes()==b'corrupt'


def test_default_archive_and_repeated_layer_still_work(monkeypatch,tmp_path):
    expected,_,_=registry_server(monkeypatch,duplicate=True)
    result=registry.public_image('author/method','one',tmp_path/'first',expected_digest=expected)
    assert registry.digest(result['archive'])==result['sha256']
    with tarfile.open(result['archive']) as tar:
        assert len(tar.getnames())==len(set(tar.getnames()))
        assert 'oci-layout' in tar.getnames()


def test_deduplicate_existing_layout_blob_without_removing_source(tmp_path):
    data=b'checked layer';key=hashlib.sha256(data).hexdigest()
    local=tmp_path/'local';shared=tmp_path/'shared';local.mkdir();shared.mkdir()
    (local/key).write_bytes(data);(shared/key).write_bytes(data)
    assert registry._share_verified_blob(local/key,shared)=='linked_existing_blob'
    assert os.path.samefile(local/key,shared/key)
    assert (local/key).read_bytes()==data


def test_unshareable_volume_retains_verified_local_copy(monkeypatch,tmp_path):
    data=b'checked layer';key=hashlib.sha256(data).hexdigest();path=tmp_path/key;path.write_bytes(data)
    def cross_volume(*args):raise OSError('cross-volume hardlink unavailable')
    monkeypatch.setattr(registry.os,'link',cross_volume)
    assert registry._share_verified_blob(path,tmp_path/'shared')=='verified_local_blob_only'
    assert path.read_bytes()==data
