"""Controller tests. Fixtures below are not scientific execution evidence."""
import copy
import io
import json
import tarfile
from concurrent.futures import ThreadPoolExecutor
import pytest
import yaml
from biopack.common import read_json,write_json,sha256,BioPackError
from biopack.web.benchmark_studies import resolve_methods,repository_candidate,plan_interface
from biopack.advisor.vector_index import MethodIndex
from evaluation.tests.test_library import library,bundle
from evaluation.tests.test_method_data import upload
from evaluation.tests.test_shared_images import caps,generated
from biopack.packaging.shared import candidates,merge_generations,make_shared_context

CID='spatial_mapping/cell_to_location@1.0.0'

def test_shared_final_r_and_system_versions_are_checked():
    from biopack.packaging.benchmark_groups import check_installed
    rows=caps();g=generated();rows[0]['environment']['r_packages']=['edgeR==4.4.2','limma (>= 3.62-0)']
    g['cluster-b']['apt_packages']=['libexample=1.2']
    inv={'image_id':'test','r_packages':{'edgeR':'4.4.2','limma':'3.62.0'},'system_packages':{'libexample':'1.2'}}
    assert check_installed(rows,g,inv)['status']=='passed'
    inv['r_packages']['edgeR']='4.0.2'
    with pytest.raises(BioPackError,match='R version conflict'):check_installed(rows,g,inv)
    inv['r_packages']['edgeR']='4.4.2';inv['system_packages']['libexample']='2.0'
    with pytest.raises(BioPackError,match='System package'):check_installed(rows,g,inv)
    del inv['r_packages']['limma']
    with pytest.raises(BioPackError,match='missing'):check_installed(rows,g,inv)

def payload(**kwargs):
    return {'request_id':'study-test-01','title':'Two methods','methods':'alpha | https://github.com/example/alpha | v1\nbeta | https://github.com/example/beta | v2',
            'goal':'Map reference single cells to spatial locations','contract_id':CID,**kwargs}

def test_source_matching_keeps_versions_and_bioconductor_identity(tmp_path):
    i=MethodIndex(tmp_path)
    rows=resolve_methods('edgeR\nScanpy | https://github.com/scverse/scanpy | 1.10.4',i)
    assert rows[0]['repository']=='https://git.bioconductor.org/packages/edgeR'
    assert rows[0]['revision']=='HEAD' and rows[0]['input_output_compatibility']=='not_verified'
    assert rows[1]['revision']=='1.10.4'
    assert repository_candidate('https://www.bioconductor.org/packages/release/bioc/html/decoupleR.html')=='https://git.bioconductor.org/packages/decoupleR'
    assert resolve_methods('unknown test package',i)[0]['source_status']=='needs_source'
    with pytest.raises(BioPackError):resolve_methods('one | https://github.com/x/y\ntwo | https://github.com/x/y',i)

def test_plan_build_idempotence_reconnect_cancel_and_request_isolation(library):
    client,app,root,_=library
    r=client.post('/api/benchmark-studies',json=payload());assert r.status_code==201,r.text
    s=r.json();assert s['status']=='ready' and client.get('/api/jobs').json()==[]
    assert client.post('/api/benchmark-studies',json=payload()).json()['id']==s['id']
    assert client.post('/api/benchmark-studies',json=payload(title='changed')).status_code==422
    url='/api/benchmark-studies/'+s['id']
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:client.post(url+'/build'),range(2)))
    assert all(r.status_code==200 for r in results),[r.text for r in results]
    ids=results[0].json()['build_jobs'];assert len(ids)==1 and results[1].json()['build_jobs']==ids
    assert len(client.get('/api/jobs').json())==1
    config=yaml.safe_load((app.state.store.root/'jobs'/ids[0]/'agent.yaml').read_text())
    assert config['benchmark_cross_source'] and config['interfaces']['preferred_contracts']==[CID]
    assert client.get(url).json()['build_jobs']==ids
    assert client.post(url+'/cancel').status_code==200
    assert client.post(url+'/build').json()['build_jobs']==ids
    assert app.state.store.get(ids[0])['status']=='cancelled'
    # A separate study may never reuse the preceding submission ID or jobs.
    second=client.post('/api/benchmark-studies',json=payload(request_id='study-test-02')).json()
    assert second['id']!=s['id'] and not second['build_jobs']

def test_bioconductor_transport_and_invalid_host(library):
    client,app,root,_=library
    s=client.post('/api/benchmark-studies',json=payload(methods='edgeR')).json()
    b=client.post('/api/benchmark-studies/'+s['id']+'/build').json()
    manifest=yaml.safe_load((app.state.store.root/'jobs'/b['build_jobs'][0]/'sources.yaml').read_text())
    assert manifest['sources'][0]['transport']=='git'
    assert client.post('/api/jobs',json={'goal':'test','repositories':[{'url':'https://git.bioconductor.org@localhost/packages/test'}]}).status_code==422

def test_reference_formats_do_not_become_validation_input(library):
    client,app,root,_=library;f=root/'reference.json';write_json(f,{'input':'h5ad','output':['cell_id','label']})
    body=payload(reference_ids=[upload(client,f)])
    s=client.post('/api/benchmark-studies',json=body).json()
    assert s['reference_formats'][0]['sha256']==sha256(f)
    b=client.post('/api/benchmark-studies/'+s['id']+'/build').json()
    j=app.state.store.get(b['build_jobs'][0]);assert j['payload']['validation']=='builtin' and not j['payload']['data_ids']

def test_model_proposal_is_queued_and_never_builds_on_its_own(library,monkeypatch):
    client,app,root,_=library
    s=client.post('/api/benchmark-studies',json=payload(contract_id=None)).json()
    assert s['status']=='planning' and len(client.get('/api/jobs').json())==1
    assert client.post('/api/benchmark-studies/'+s['id']+'/build').status_code==422
    from biopack.packaging.model import Model
    def ask(self,*args):
        write_json(app.state.store.root/'jobs'/s['plan_job']/'model/usage.json',{'calls':[],'test_fixture':True})
        return {'decision':'existing','contract_id':CID,'definition_json':'','reason':'fixture decision','missing_information':[]}
    monkeypatch.setattr(Model,'ask',ask)
    summary=plan_interface(app.state.store.root/'jobs'/s['plan_job']);app.state.store.update(s['plan_job'],'passed',summary)
    after=client.get('/api/benchmark-studies/'+s['id']).json()
    assert after['status']=='ready' and after['proposal']['reason']=='fixture decision'
    assert not after['build_jobs'] and len(client.get('/api/jobs').json())==1

def test_cross_source_is_opt_in_conflicts_split_and_sources_remain_separate(tmp_path):
    rows=caps();rows[1]['source_ids']=['other'];g=generated()
    assert not candidates(rows) and len(candidates(rows,cross_source=True))==1
    g['cluster-b']['install_commands']=[['python','-m','pip','check']]
    merged=merge_generations(rows,g,cross_source=True);assert merged['install_commands']==g['cluster-b']['install_commands']
    source=[]
    for sid in ['code','other']:
        p=tmp_path/sid;p.mkdir();(p/'README.md').write_text(sid)
        source.append({'source_id':sid,'source_dir':str(p),'original':'https://github.com/example/'+sid,'files':[{'path':'README.md','sha256':sha256(p/'README.md')}]})
    tools,_=make_shared_context(tmp_path/'context',rows,g,{'sources':source},'example:fixed',{'device':'cpu','benchmark_cross_source':True})
    assert (tmp_path/'context/sources/code/README.md').read_text()=='code'
    assert (tmp_path/'context/sources/other/README.md').read_text()=='other'
    assert tools['cluster-b']['source']['source_ids']==['other'] and len(tools['cluster-b']['source']['snapshots'])==1
    rows[1]['environment']['pip']=['scikit-learn==1.5.0'];assert not candidates(rows,cross_source=True)
    g['cluster-b']['pip_requirements']=['scikit-learn==1.5.0']
    with pytest.raises(BioPackError,match='pins'):merge_generations(rows,g,cross_source=True)

def test_export_keeps_shared_image_once_original_bundles_and_missing_methods(library):
    client,app,root,_=library
    s=client.post('/api/benchmark-studies',json=payload(methods=payload()['methods']+'\nmissing | https://github.com/example/missing')).json()
    s=client.post('/api/benchmark-studies/'+s['id']+'/build').json();job=s['build_jobs'][0]
    out=app.state.store.root/'jobs'/job/'output/methods';out.mkdir(parents=True)
    originals=[]
    from biopack.packaging.delivery import prepare_delivery
    for name in ['alpha','beta']:
        path=bundle(out,name,'a');b=read_json(path);b['assets']=[];b['tool']['tool_id']=name;b['tool']['original_entrypoint']='test.fixture';b['tool']['source']={'snapshots':[{'original':'https://github.com/example/'+name}]}
        image=path.parent/'image.docker.tar';image.write_bytes(b'unit-test image, never scientific evidence')
        b['artifacts']['docker_archive']={'path':image.name,'status':'passed','sha256':sha256(image)};write_json(path,b);prepare_delivery(path);originals.append((path,sha256(path)))
    app.state.store.update(job,'failed',{'error':{'code':'E_TEST','message':'Third fixture method failed'}})
    r=client.get('/api/benchmark-studies/'+s['id']+'/export');assert r.status_code==200,r.text
    with tarfile.open(fileobj=io.BytesIO(r.content)) as tar:
        members=tar.getmembers();images=[m for m in members if m.name.startswith('images/')];assert len(images)==1
        links=[m for m in members if m.islnk()];assert len(links)==2 and all(x.linkname==images[0].name for x in links)
        manifest=json.load(tar.extractfile('method-set.json'));assert len(manifest['methods'])==3 and len(manifest['deliveries'])==2
        assert manifest['jobs'][0]['status']=='failed'
        for member in members:assert not any(sensitive in member.name for sensitive in ['connection.json','agent.yaml','jobs.sqlite3','model-credentials'])
    assert all(sha256(p)==h for p,h in originals)
    (originals[0][0].parent/'image.docker.tar').write_bytes(b'changed')
    assert client.get('/api/benchmark-studies/'+s['id']+'/export').status_code==422
