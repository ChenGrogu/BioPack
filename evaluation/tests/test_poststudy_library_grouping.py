"""Display and preference tests; no container or scientific execution."""
import importlib.util
from pathlib import Path
import pytest
from evaluation.tests.test_library import library, bundle
from biopack.common import read_json, write_json, sha256
from biopack.registry import register_bundle
from biopack import method_docs
from biopack.web import method_library


def load(name):
    import importlib
    return importlib.import_module({'execution': 'biopack.execution', 'runtime_evidence': 'biopack.runtime_evidence', 'feedback': 'biopack.packaging.feedback', 'r_versions': 'biopack.packaging.r_versions', 'environments': 'biopack.packaging.environments', 'source_identity': 'biopack.method_docs', 'method_library': 'biopack.web.method_library'}[name])


@pytest.fixture(autouse=True)
def private_index(tmp_path,monkeypatch):
    monkeypatch.setenv('BIOPACK_ENVIRONMENT_REGISTRY',str(tmp_path/'inventory.sqlite3'))
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG',str(tmp_path/'no-runtime.json'))
    monkeypatch.delenv('BIOPACK_WSL_DISTRO',raising=False)


def test_registry_method_group_keeps_existing_preference_and_bundle(library,monkeypatch):
    client,app,root,_=library
    paths=[]
    for name in ['rna','atac']:
        path=bundle(root,name,'a');value=read_json(path)
        value['tool']['tool_id']='example-edger-'+name
        value['tool']['source']={'url':'https://bioconductor.org/packages/edgeR/','version':'4.4.2'}
        write_json(path,value);register_bundle(path);paths.append(path)
    originals=[sha256(p) for p in paths]
    # Existing implementation uses the tool fallback for these R locations.
    monkeypatch.setattr(method_library,'source_identity',lambda source:None)
    old=client.get('/api/methods').json();assert len(old)==2
    for item in old:
        assert client.put('/api/methods/'+item['method_id']+'/organization',json={'title':'My saved R method','tags':['preserved']}).status_code==200
    monkeypatch.setattr(method_docs,'source_identity',load('source_identity').source_identity)
    monkeypatch.setattr(method_library,'source_identity',method_docs.source_identity)
    staged=load('method_library')
    monkeypatch.setattr(method_library,'inventory',staged.inventory)
    merged=client.get('/api/methods').json()
    assert len(merged)==1 and len(merged[0]['capabilities'])==2
    assert merged[0]['organization']['title']=='My saved R method'
    assert merged[0]['organization']['tags']==['preserved']
    assert [sha256(p) for p in paths]==originals
    assert all('method:'+item['method_id'] in app.state.store.library_metadata() for item in old)
