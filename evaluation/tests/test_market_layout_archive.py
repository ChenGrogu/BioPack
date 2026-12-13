import hashlib,json,tarfile
import pytest
from biopack.market.registry import archive_public_layout


def layout(root):
    folder=root/'download';blobs=folder/'blobs/sha256';blobs.mkdir(parents=True)
    def blob(data):
        key=hashlib.sha256(data).hexdigest();(blobs/key).write_bytes(data)
        return {'digest':'sha256:'+key,'size':len(data),'mediaType':'application/octet-stream'}
    config=blob(b'{"architecture":"amd64","os":"linux"}')
    layer=blob(b'original-source-and-environment\n'*70000)
    manifest=blob(json.dumps({'schemaVersion':2,'config':config,'layers':[layer]}).encode())
    (folder/'index.json').write_text(json.dumps({'schemaVersion':2,'manifests':[manifest]}))
    (folder/'oci-layout').write_text('{"imageLayoutVersion":"1.0.0"}')
    (folder/'image.oci.tar').write_bytes(b'older partial archive')
    return folder,manifest,layer


def test_rearchive_preserves_prior_attempt_and_checks_all_blobs(tmp_path):
    source,manifest,layer=layout(tmp_path)
    result=archive_public_layout(source,tmp_path/'new',manifest['digest'])
    assert (source/'image.oci.tar').read_bytes()==b'older partial archive'
    assert result['sha256']==hashlib.sha256((tmp_path/'new/image.oci.tar').read_bytes()).hexdigest()
    with tarfile.open(result['archive']) as tar:
        for item in result['blobs']:
            data=tar.extractfile('blobs/sha256/'+item['digest'][7:]).read()
            assert hashlib.sha256(data).hexdigest()==item['digest'][7:]
    assert len(result['blobs'])==3


def test_same_length_corrupt_blob_rejected_without_success_receipt(tmp_path):
    source,manifest,layer=layout(tmp_path)
    p=source/'blobs/sha256'/layer['digest'][7:];p.write_bytes(b'X'*layer['size'])
    with pytest.raises(ValueError,match='blob checksum mismatch'):
        archive_public_layout(source,tmp_path/'new',manifest['digest'])
    assert not (tmp_path/'new/receipt.json').exists()
    assert json.loads((tmp_path/'new/progress.json').read_text())['status']=='failed'


def test_pinned_manifest_and_missing_blob_are_not_silently_replaced(tmp_path):
    source,manifest,layer=layout(tmp_path)
    with pytest.raises(ValueError,match='pinned manifest'):
        archive_public_layout(source,tmp_path/'wrong','sha256:'+'0'*64)
    (source/'blobs/sha256'/layer['digest'][7:]).unlink()
    with pytest.raises(ValueError,match='Missing'):
        archive_public_layout(source,tmp_path/'missing',manifest['digest'])
    assert not (tmp_path/'wrong').exists() and not (tmp_path/'missing').exists()
