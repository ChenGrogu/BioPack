"""Mixed legacy asset manifests must not hide errors or break other entries."""
import json

import pytest

from biopack.market import assets
from biopack.market.oci import digest


def setup_root(tmp_path, monkeypatch):
    methods=[{'method_id':'one','method_name':'Example','category':'test','assets':'reference'},
             {'method_id':'two','method_name':'Other','category':'test','assets':'reference'}]
    (tmp_path/'catalogue.json').write_text(json.dumps({'methods':methods}))
    sources={name:{'method_id':name,'name':method,'selected_version':'1.0','commit':'c'*40}
             for name,method in [('one','Example'),('two','Other')]}
    monkeypatch.setattr(assets,'selected_sources',lambda root:sources)
    return sources


def manifest(tmp_path, folder='first', **fields):
    directory=tmp_path/'assets'/folder;directory.mkdir(parents=True)
    data=directory/'reference.txt';data.write_bytes(b'asset checksum fixture')
    path=directory/'asset-manifest.json'
    value={'files':[{'name':data.name,'sha256':digest(data)}],**fields}
    path.write_text(json.dumps(value))
    return path,data


def test_legacy_manifest_identity_from_pinned_source_only(tmp_path,monkeypatch):
    sources=setup_root(tmp_path,monkeypatch)
    path,_=manifest(tmp_path,source_commit='c'*40)
    sources['one'].update(runtime_asset_manifest=str(path),runtime_asset_manifest_sha256=digest(path))
    original=path.read_bytes();report=assets.index(tmp_path)
    assert report['records'][0]['status']=='available_locally'
    assert report['records'][0]['analysis_with_image']=='not_run'
    assert report['records'][0]['identity_source']=='checksum_pinned_method_record'
    assert path.read_bytes()==original


def test_unlinked_directory_name_cannot_assign_a_method(tmp_path,monkeypatch):
    setup_root(tmp_path,monkeypatch);manifest(tmp_path,folder='Example-1.0')
    report=assets.index(tmp_path)
    assert report['local_assets'][0]['status']=='unmatched_manifest'
    assert all(row['status']=='not_downloaded' for row in report['records'])


@pytest.mark.parametrize('problem',['checksum','commit','identity','partial_identity','traversal','empty','changed_file','malformed','descriptor'])
def test_bad_manifest_preserved_without_blocking_valid_asset(tmp_path,monkeypatch,problem):
    sources=setup_root(tmp_path,monkeypatch)
    path,data=manifest(tmp_path,software='Example',software_version='1.0',source_commit='c'*40)
    source=sources['one'];source.update(runtime_asset_manifest=str(path),runtime_asset_manifest_sha256=digest(path))
    record=json.loads(path.read_text())
    if problem=='checksum':source['runtime_asset_manifest_sha256']='f'*64
    elif problem=='commit':source['commit']='d'*40
    elif problem=='identity':record['software']='Wrong'
    elif problem=='partial_identity':record.pop('software_version')
    elif problem=='traversal':record['files'][0]['name']='../reference.txt'
    elif problem=='empty':record['files']=[]
    elif problem=='descriptor':record['files']=['not a file descriptor']
    elif problem=='changed_file':data.write_bytes(b'changed')
    if problem=='malformed':path.write_text('{broken')
    elif problem not in ['checksum','commit','changed_file']:
        path.write_text(json.dumps(record));source['runtime_asset_manifest_sha256']=digest(path)
    manifest(tmp_path,folder='second',software='Other',software_version='1.0')
    original=path.read_bytes();report=assets.index(tmp_path)
    assert report['local_assets'][0]['status']=='failed'
    assert report['records'][0]['status']!='available_locally'
    assert report['records'][1]['status']=='available_locally'
    assert report['records'][1]['analysis_with_image']=='not_run'
    assert path.read_bytes()==original


def test_wrong_version_is_not_bound_to_current_method(tmp_path,monkeypatch):
    setup_root(tmp_path,monkeypatch)
    manifest(tmp_path,software='Example',software_version='0.9')
    report=assets.index(tmp_path)
    assert report['local_assets'][0]['status']=='available_locally'
    assert report['records'][0]['status']=='not_downloaded'
