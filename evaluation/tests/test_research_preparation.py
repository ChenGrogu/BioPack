import copy
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from biopack.advisor.vector_index import MethodIndex
from biopack.common import BioPackError, contract, read_json, write_json, sha256
from biopack.interfaces.fixtures import create_requests
from biopack.registry import register_bundle
from evaluation.tests.test_library import library, bundle
from evaluation.tests.test_method_data import upload


def tiny_catalog():
    return {'version':'test.1','as_of':'2026-12-01','methods':[
        {'method_id':'rna','method_name':'RNA Method','domains':['scrna'],'category':'注释/标签转移','main_use':'cell annotation reference labels',
         'aliases':[],'input_data':'RNA counts','output_data':'cell labels','code_url':'https://github.com/test/rna'},
        {'method_id':'atac','method_name':'Peak Caller','domains':['scatac'],'category':'峰识别与区域处理','main_use':'ATAC peak calling fragments',
         'aliases':[],'input_data':'fragments','output_data':'peaks','code_url':'https://github.com/test/atac'}]}


def test_offline_index_persists_filters_and_detects_tampering(tmp_path):
    index=MethodIndex(tmp_path,tiny_catalog());first=index.search('细胞注释')
    assert first['results'][0]['method_id']=='rna'
    assert index.search('peak calling',['scatac'])['results'][0]['method_id']=='atac'
    assert not index.search('unmentioned-token-xyz')['results']
    assert MethodIndex(tmp_path,tiny_catalog()).ensure()[1]['fingerprint']==first['index']['fingerprint']
    folder,_=index.ensure();(folder/'documents.json').write_text('[]')
    with pytest.raises(BioPackError,match='changed'):index.search('rna')


def test_versioned_dependencies_remain_separate_and_index_is_invalidated(tmp_path):
    index=MethodIndex(tmp_path,tiny_catalog());old=index.ensure()[0]
    def report(rev,pin):return {'sources':[{'source_id':'repo','kind':'repository','status':'resolved','original':'https://github.com/test/rna',
        'commit':rev,'snapshot_sha256':'f'*64,'evidence':[{'file':'pyproject.toml','text':'[project]\ndependencies = ["numpy=='+pin+'"]\n'}]}]}
    assert index.ingest_sources(report('a'*40,'1.26.4'))['count']==1
    assert index.ingest_sources(report('b'*40,'2.2.6'))['count']==1
    result=index.search('RNA Method')['results'][0]
    assert len(result['dependencies'])==2
    assert {r['revision'] for r in result['dependencies']}=={'a'*40,'b'*40}
    assert all(d['status']=='declared_not_installed' for d in result['dependencies'])
    assert old.is_dir() and index.ensure()[0]!=old
    # A method name or unpinned source is insufficient to add dependency evidence.
    bad=report('','1');assert index.ingest_sources(bad)['count']==0


def prepare_payload(client,root):
    paths=[]
    for name,image in [('alpha','a'),('beta','b')]:
        path=bundle(root,name,image);register_bundle(path);paths.append(path)
    spec=contract('spatial_mapping/cell_to_location@1.0.0')
    request_path=create_requests(spec,root/'valid')[0]
    request=read_json(request_path)
    inputs=[request_path.parent/d['path'] for d in request['inputs'].values()]
    entries=client.get('/api/bundles').json()
    return {'request_id':'preparation-test-01','title':'Input preflight','entry_ids':[e['entry_id'] for e in entries],
            'request_ids':[upload(client,request_path)],'data_ids':[upload(client,p) for p in inputs]},paths


def test_benchmark_same_bytes_export_resume_and_no_execution(library):
    client,app,root,_=library;payload,paths=prepare_payload(client,root)
    before=[sha256(p) for p in paths]
    response=client.post('/api/benchmarks',json=payload);assert response.status_code==201,response.text
    result=response.json();assert result['status']=='passed'
    assert len({row['request_sha256'] for row in result['rows']})==1
    assert all(row['analysis']=='not_run' for row in result['rows'])
    assert client.post('/api/benchmarks',json=payload).json()['id']==result['id']
    assert client.post('/api/benchmarks',json={**payload,'title':'changed'}).status_code==422
    archive=client.get('/api/benchmarks/'+result['id']+'/export');assert archive.status_code==200
    with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
        assert z.testzip() is None
        plan=json.loads(z.read('preparation.json'))
        for name,h in plan['files'].items():assert hashlib.sha256(z.read(name)).hexdigest()==h
        assert hashlib.sha256(z.read(plan['requests'][0]['path'])).hexdigest()==result['rows'][0]['request_sha256']
        assert 'run-benchmark.py' in z.namelist()
        assert not any(n.endswith(('.sif','.tar')) for n in z.namelist())
    assert client.get('/api/jobs').json()==[]
    assert [sha256(p) for p in paths]==before
    prepared=app.state.store.root/'benchmarks'/result['id']
    (prepared/result['requests'][0]['path']).write_text('{}')
    assert client.get('/api/benchmarks/'+result['id']+'/export').status_code==422


def test_benchmark_refuses_same_id_with_changed_semantics(library,monkeypatch):
    client,app,root,_=library;payload,_=prepare_payload(client,root)
    from biopack.web import benchmark_prep
    original=benchmark_prep.snapshot;count=[0]
    def changed(cid):
        count[0]+=1;s=original(cid)
        if count[0]==2:s['scope']='A different scientific interpretation'
        return s
    monkeypatch.setattr(benchmark_prep,'snapshot',changed)
    response=client.post('/api/benchmarks',json=payload)
    assert response.status_code==422 and 'E_BENCHMARK_INTERFACE' in response.text
    assert client.get('/api/benchmarks').json()[0]['status']=='failed'
    assert client.get('/api/jobs').json()==[]


def test_knowledge_api_and_new_pages_remain_authenticated(library):
    client,_,_,_=library
    assert client.get('/preparation.html').status_code==200
    assert client.get('/api/knowledge/index',headers={'Authorization':''}).status_code==401
    result=client.post('/api/knowledge/search',json={'query':'bulk RNA differential expression','domains':['bulk_rna']})
    assert result.status_code==200 and result.json()['index']['method_count']>400
    assert all('bulk_rna' in r['domains'] for r in result.json()['results'])
    assert client.post('/api/knowledge/search',json={'query':'x','domains':['proteomics']}).status_code==422


def test_generated_usage_docs_have_real_schema_and_no_hpc_claim(tmp_path):
    from biopack.usage_docs import prepare_usage,SLURM
    names=prepare_usage(tmp_path,{'contract_id':'spatial_mapping/cell_to_location@1.0.0','tool':{'tool_id':'example'}})
    assert 'run-slurm.sh' in names
    spec=read_json(tmp_path/'input-output-specification.json')
    assert '$ref' not in json.dumps(spec['input_schema'])
    assert spec['input_schema']['required']
    assert 'SLURM_CPUS_PER_TASK' in SLURM and 'Request memory exceeds' in SLURM
    text=(tmp_path/'INPUT_OUTPUT.md').read_text(encoding='utf-8')
    assert 'not evidence of validation on Slurm/HPC' in text
    assert all('--runtime '+r in text for r in ['docker','singularity','apptainer'])


def test_benchmark_checks_actual_frozen_delivery_not_only_catalogue(library):
    client,app,root,_=library;payload,paths=prepare_payload(client,root)
    frozen=paths[1].parent/'interface.json';value=read_json(frozen)
    value['output_schema']['properties']['semantic_type']={'const':'predicted_expression'}
    write_json(frozen,value)
    response=client.post('/api/benchmarks',json=payload)
    assert response.status_code==422 and 'E_BENCHMARK_INTERFACE' in response.text
    assert client.get('/api/jobs').json()==[]


def test_measured_inventory_is_not_a_dependency_claim(tmp_path):
    path=tmp_path/'bundle.json';write_json(path,{'image_id':'sha256:image'})
    index=MethodIndex(tmp_path/'index',tiny_catalog())
    row={'image_id':'sha256:image','inventory':{'status':'passed','image_id':'sha256:image','python_packages':{'numpy':'2.2.6'}},
         'bindings':[{'bundle':str(path),'bundle_sha256':sha256(path),'sources':[['https://github.com/test/rna','a'*40]]}]}
    assert index.ingest_environments([row])['count']==1
    item=index.search('RNA Method')['results'][0]['dependencies'][0]
    assert item['status']=='measured_environment_inventory'
    assert item['requirements'][0]['scope']=='present_in_environment_not_necessarily_required_by_method'
    assert item['revalidation_required'] is True
    write_json(path,{'image_id':'changed'})
    assert index.ingest_environments([row])['count']==0


def test_recommendations_reject_transformed_counts_and_tampered_conversion(library):
    client,app,root,_=library
    from biopack.web.data_prep import recommendations
    report={'status':'passed','goal':'bulk RNA differential expression edgeR',
            'datasets':[{'descriptor':{'modality':'rna','observation_unit':'biological_sample','scale':'log1p'}}]}
    result=recommendations(app.state.store,report)
    edger=[m for m in result['excluded'] if m['method_name']=='edgeR']
    assert edger and edger[0]['assessment']['status']=='incompatible'
    key='a'*32;folder=app.state.store.root/'prepared'/key;folder.mkdir(parents=True)
    data=folder/'data.h5ad';data.write_bytes(b'changed')
    report['datasets'][0]['path']='data.h5ad';report['datasets'][0]['sha256']='b'*64
    report['datasets'][0]['descriptor'].update(path='data.h5ad',sha256='b'*64)
    write_json(folder/'conversion.json',report)
    assert client.get('/api/data/preparations/'+key+'/recommendations').status_code==422


def test_benchmark_picker_uses_delivered_digest_and_still_rejects_mixed_snapshots(library):
    from biopack.advisor.vector_index import digest
    from biopack.interfaces.snapshot import delivered_snapshot
    client, _, root, _ = library
    payload, paths = prepare_payload(client, root)
    rows = client.get('/api/bundles').json()
    assert len(rows) == 2 and all(r['benchmark_compatible'] for r in rows)
    assert {r['frozen_definition_sha256'] for r in rows} == {digest(delivered_snapshot(paths[0]))}
    # Both deliveries can be checked separately. Their published definitions differ.
    spec = delivered_snapshot(paths[1])
    spec['name'] = {'en': 'Alternate documented name'}
    write_json(paths[1].parent / 'input-output-specification.json', spec)
    rows = client.get('/api/bundles').json()
    assert len({r['contract_id'] for r in rows}) == 1
    assert all(r['benchmark_compatible'] for r in rows)
    assert {r['frozen_definition_sha256'] for r in rows} == {digest(delivered_snapshot(p)) for p in paths}
    response = client.post('/api/benchmarks', json=payload)
    assert response.status_code == 422 and 'E_BENCHMARK_INTERFACE' in response.text
    assert client.get('/api/jobs').json() == []


def test_benchmark_picker_does_not_hide_unverifiable_methods(library):
    client, _, root, _ = library
    _, paths = prepare_payload(client, root)
    (paths[0].parent / 'interface.json').unlink()
    path = paths[1].parent / 'interface.json'
    spec = read_json(path)
    spec['scope'] = 'A different scientific interpretation'
    write_json(path, spec)
    rows = client.get('/api/bundles').json()
    assert len(rows) == 2 and not any(row['benchmark_compatible'] for row in rows)
    assert sum(row['frozen_definition_sha256'] is None for row in rows) == 1
