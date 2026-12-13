import json
import pytest
from biopack.market.oci import digest
from biopack.market.runtime_assets import resources, bind_arguments, cache_config
from biopack.market.install import software_identity


def fixture(tmp_path):
    file=tmp_path/'reference.rds'; file.write_bytes(b'reference fixture, not scientific data')
    path=tmp_path/'manifest.json'; path.write_text(json.dumps({'files':[{'name':file.name,'sha256':digest(file)}]}))
    return {'runtime_asset_manifest':str(path),'runtime_asset_manifest_sha256':digest(path),
            'r_bioc_file_cache':{'package':'Example','subdirectory':'resources',
                'resources':[{'resource_name':'Pathway','file':file.name}]}},path,file


def test_readonly_resources_and_portable_config(tmp_path):
    source,path,file=fixture(tmp_path); rows=resources(source,tmp_path)
    assert bind_arguments(rows)==['-v',str(file.resolve())+':/assets/reference.rds:ro']
    config=cache_config(source,rows)
    assert config['resources'][0]['path']=='/assets/reference.rds'
    assert str(tmp_path) not in json.dumps(config)
    assert 'runtime_asset_manifest_sha256' in software_identity(source)


@pytest.mark.parametrize('change',['manifest','data','outside','duplicate','traversal','missing'])
def test_resource_failures(tmp_path,change):
    source,path,file=fixture(tmp_path)
    if change=='manifest':path.write_text('{}')
    elif change=='data':file.write_bytes(b'changed')
    elif change=='outside':
        with pytest.raises(ValueError,match='outside'):resources(source,tmp_path/'other')
        return
    elif change=='missing':file.unlink()
    else:
        body=json.loads(path.read_text())
        if change=='duplicate':body['files']*=2
        else:body['files'][0]['name']='../reference.rds'
        path.write_text(json.dumps(body));source['runtime_asset_manifest_sha256']=digest(path)
    with pytest.raises(ValueError):resources(source,tmp_path)


def test_cache_rejects_unverified_or_duplicate_resource(tmp_path):
    source,_,_=fixture(tmp_path); rows=resources(source,tmp_path)
    source['r_bioc_file_cache']['resources'][0]['file']='not_verified.rds'
    with pytest.raises(ValueError,match='unverified'):cache_config(source,rows)
    source['r_bioc_file_cache']['resources']=[{'resource_name':'Pathway','file':'reference.rds'}]*2
    with pytest.raises(ValueError,match='duplicate'):cache_config(source,rows)


def test_cache_needs_manifest():
    with pytest.raises(ValueError,match='requires'):resources({'r_bioc_file_cache':{'package':'Example'}})


def test_asset_identity_changes_with_manifest(tmp_path):
    source,_,_=fixture(tmp_path); other={**source,'runtime_asset_manifest_sha256':'f'*64}
    assert software_identity(source)!=software_identity(other)
