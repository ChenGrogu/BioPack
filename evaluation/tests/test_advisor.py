import json
import time
import uuid
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from biopack.web.app import create_app
from biopack.advisor.schemas import Profile
from biopack.advisor.knowledge import knowledge,metadata
from biopack.advisor.engine import recommend, infer_local, assess

def method(name):return next(m for m in knowledge()['methods'] if m['method_name']==name)
def profile(**values):return Profile(**values).model_dump()

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('BIOPACK_TOOL_REGISTRY',str(tmp_path/'registry.json'))
    app=create_app(tmp_path/'state',token='advisor-test-token',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer advisor-test-token'}) as c:yield c,app

def send(c,text,p=None,mode='local',key=None,uploads=None,request_id=None):
    key=key or c.post('/api/advisor/conversations',json={'title':'Test consultation'}).json()['id']
    r=c.post(f'/api/advisor/conversations/{key}/messages',json={'message':text,'profile':p or {},'mode':mode,'request_id':request_id or uuid.uuid4().hex,'upload_ids':uploads or []})
    assert r.status_code==202,r.text
    for _ in range(150):
        result=c.get('/api/advisor/conversations/'+key).json()
        if result['turns'][-1]['status'] not in ('queued','running'):return result
        time.sleep(.02)
    pytest.fail('consultation timeout')

def test_bundled_catalog_has_sources_and_distinct_identities():
    assert metadata()['method_count']==464
    assert len(metadata()['categories'])==34
    assert method('SATURN')['primary_doi']!=method('satuRn')['primary_doi']
    assert method('MIRA')['platform']=='Python'
    assert all(m['paper_url'] for m in knowledge()['methods'])

def test_h5ad_is_not_a_modality_or_counts():
    p=infer_local('我有一个h5ad，不清楚可以做什么',profile())
    assert p['domains']==[] and p['representation']=='unknown'
    r=recommend(p,'h5ad');assert not r['recommendations'] and 'h5ad' in r['questions'][0]

@pytest.mark.parametrize('rep',['log1p','normalized','gene_activity','predicted'])
def test_counts_methods_reject_semantic_relabelling(rep):
    a=assess(method('DESeq2'),profile(domains=['bulk_rna'],representation=rep,biological_replicates='yes'))
    assert a['status']=='incompatible' and a['blocking_reasons']

def test_conditions_without_replicates_are_not_cell_level_de():
    p=profile(domains=['bulk_rna'],categories=['差异表达/可及性'],representation='raw_counts',biological_replicates='no',comparison='condition')
    r=recommend(p,'DESeq2 edgeR')
    assert not r['recommendations'] and r['excluded']
    assert all('生物学重复' in str(m['assessment']) for m in r['excluded'])

def test_cpu_and_unknown_gpu_are_different():
    p=profile(domains=['scrna'],device='cpu')
    assert assess(method('Nicheformer'),p)['status']=='incompatible'
    m=next(m for m in knowledge()['methods'] if m['gpu_requirement']=='not_confirmed')
    a=assess(m,p);assert a['status']=='needs_information'
    assert 'CPU' in str(a['requirements'])

def test_coordinate_gate_is_specific_to_documented_inputs():
    p=profile(domains=['spatial'],spatial_coordinates='no')
    assert assess(method('SpatialDE'),p)['status']=='incompatible'
    assert assess(method('Tangram'),p)['status']!='incompatible'

def test_paired_requirement_does_not_accept_unpaired_or_silent_subset():
    m=next(m for m in knowledge()['methods'] if m['pairing']=='paired')
    assert assess(m,profile(pairing='unpaired'))['status']=='incompatible'
    assert any('配对子集' in s for s in assess(m,profile(pairing='partial'))['requirements'])

@pytest.mark.parametrize('domain,category',[
 ('scrna','注释/标签转移'),('scatac','降维/聚类'),('rna_atac','跨模态整合/匹配/预测'),
 ('spatial','空间定位/去卷积'),('bulk_rna','差异表达/可及性'),('bulk_atac','峰识别与区域处理')])
def test_six_scenarios_retrieve_only_matching_domain(domain,category):
    r=recommend(profile(domains=[domain],categories=[category]),category)
    assert r['recommendations']
    assert all(domain in m['domains'] and m['category']==category for m in r['recommendations'])
    assert all(m['availability']['status']=='not_matched_in_library' for m in r['recommendations'])

def test_conversation_followup_persists_and_export_contains_evidence(client):
    c,app=client
    first=send(c,'我有bulk RNA原始counts，每组3个生物学重复，需要处理组和对照组差异表达')
    assert first['turns'][-1]['status']=='completed'
    second=send(c,'只有CPU，必须离线，请比较DESeq2和edgeR',key=first['id'])
    r=second['turns'][-1]['result'];assert r['profile']['representation']=='raw_counts'
    assert r['profile']['device']=='cpu' and r['profile']['offline']=='yes'
    assert r['execution_status']=='not_run' and all(m['paper_url'] for m in r['recommendations'])
    assert all('离线' in str(m['assessment']['caveats']) for m in r['recommendations'])
    assert len(c.get('/api/advisor/conversations/'+first['id']).json()['turns'])==2
    assert (app.state.store.root/'consultations'/first['id']/second['turns'][-1]['id']/'result.json').is_file()

def test_auth_scope_rejection_and_idempotent_submit(client):
    c,_=client
    assert c.get('/api/advisor/catalog',headers={'Authorization':''}).status_code==401
    req=uuid.uuid4().hex;first=send(c,'我想做宏基因组组装',request_id=req)
    r=first['turns'][-1]['result'];assert r['scope_status']=='out_of_scope' and not r['recommendations']
    again=send(c,'我想做宏基因组组装',request_id=req,key=first['id']);assert len(again['turns'])==1
    bad=c.post('/api/advisor/conversations/'+first['id']+'/messages',json={'message':'x','profile':{'domains':['proteomics']},'request_id':uuid.uuid4().hex})
    assert bad.status_code==422
    assert c.get('/api/advisor/conversations/unknown').status_code==404

def test_handoff_is_a_draft_and_not_a_job(client):
    c,_=client;r=send(c,'我有scRNA原始counts，想用Scanpy做完整流程，只有CPU')
    chosen=r['turns'][-1]['result']['recommendations'][0]
    before=c.get('/api/jobs').json()
    draft=c.post(f'/api/advisor/conversations/{r["id"]}/handoff/{chosen["method_id"]}')
    assert draft.status_code==200,draft.text
    assert draft.json()['mode']=='package' and draft.json()['goal']
    assert c.get('/api/jobs').json()==before
    assert c.post(f'/api/advisor/conversations/{r["id"]}/handoff/M-invented').status_code==422

class GuessingModel:
    def __init__(self,*args,**kwargs):self.usage={'calls':[]}
    def ask(self,purpose,payload,schema):
        self.usage['calls'].append({'purpose':purpose,'status':'passed'})
        if purpose.endswith('understanding'):
            assert 'secret-cell-id' not in json.dumps(payload)
            return {'profile':profile(domains=['scrna'],categories=['注释/标签转移'],representation='raw_counts'),'summary':'模型测试响应'}
        return {'summary':'比较结果','recommendations':[{'method_id':'invented','reason':'假的'}]}

def test_model_cannot_invent_counts_or_methods_and_file_values_stay_local(client,tmp_path):
    import anndata as ad
    import numpy as np
    c,app=client;app.state.consultations.model_factory=GuessingModel
    a=ad.AnnData(np.array([[17039.,2.],[1.,3.]]));a.obs_names=['secret-cell-id','other-cell'];p=tmp_path/'test.h5ad';a.write_h5ad(p)
    with p.open('rb') as f:uid=c.post('/api/uploads',files={'file':(p.name,f)}).json()['id']
    r=send(c,'这是我的h5ad，请考虑细胞注释',mode='llm',uploads=[uid])['turns'][-1]['result']
    assert r['profile']['representation']=='unknown'
    assert r['model_status']=='partial' and r['recommendations']
    assert all(m['method_id']!='invented' for m in r['recommendations'])
    assert 'secret-cell-id' not in json.dumps(r) and '17039' not in json.dumps(r)

def test_failure_is_disclosed_and_local_matching_still_works(client):
    class Fails(GuessingModel):
        def ask(self,*args):raise RuntimeError('provider failed')
    c,app=client;app.state.consultations.model_factory=Fails
    r=send(c,'scRNA细胞注释，只有CPU',mode='llm')['turns'][-1]['result']
    assert r['engine']=='local' and r['model_status']=='failed' and r['warnings'] and r['recommendations']

def test_local_explicit_facts_and_changed_constraints():
    p=infer_local('bulk RNA原始整数counts，每组3位独立供体，物种是人，必须离线',profile())
    assert p['representation']=='raw_counts' and p['biological_replicates']=='yes'
    assert p['species']=='Homo sapiens' and p['offline']=='yes'
    p=infer_local('现在可以联网',p)
    assert p['offline']=='no' and p['biological_replicates']=='yes'


def test_explicit_english_count_units_and_unknown_h5ad():
    for label in ('raw UMI counts','raw read counts','raw counts','raw integer counts'):
        assert infer_local('human scRNA '+label+' in h5ad',profile())['representation']=='raw_counts'
    assert infer_local('scRNA integer matrix in h5ad',profile())['representation']=='unknown'


def test_advisor_preserves_selected_response_configuration(client,tmp_path):
    c,app=client;captured={}
    def factory(config,*args,**kwargs):
        captured.update(config)
        return object()
    app.state.consultations.model_factory=factory
    app.state.consultations._model({'model':{'provider':'openai_compatible','max_output_tokens':32768,'timeout_seconds':900,'max_calls':None}},tmp_path)
    assert captured['max_output_tokens']==32768 and captured['timeout_seconds']==900
    assert captured['max_calls'] is None

def test_library_matches_source_not_ambiguous_method_name():
    p=profile(domains=['spatial'],categories=['空间定位/去卷积'])
    installed=[{'identity':'https://github.com/broadinstitute/Tangram.git','method_id':'local-tangram','default_title':'Tangram','capabilities':[{'contract_id':'mapping/example@1.0.0'}]},
               {'identity':'https://github.com/unrelated/Tangram','method_id':'other','default_title':'Tangram','capabilities':[]}]
    r=next(m for m in recommend(p,'Tangram',installed)['recommendations'] if m['method_name']=='Tangram')
    assert r['availability']['status']=='matching_source_in_library'
    assert [m['method_id'] for m in r['availability']['methods']]==['local-tangram']
    assert r['evidence_status']=='literature_and_documentation_only'

def test_explicit_file_declarations_survive_followup_and_conflicts_are_visible(client,tmp_path):
    import anndata as ad
    import numpy as np
    c,_=client
    a=ad.AnnData(np.array([[1.,2.],[3.,4.]]))
    a.uns['biopack']={'modality':'rna','observation_unit':'cell','scale':'log1p'}
    path=tmp_path/'declared.h5ad';a.write_h5ad(path)
    with path.open('rb') as f:uid=c.post('/api/uploads',files={'file':(path.name,f)}).json()['id']
    first=send(c,'想做细胞注释',uploads=[uid])
    assert first['profile']['domains']==['scrna'] and first['profile']['representation']=='log1p'
    second=send(c,'请继续推荐',p={'representation':'raw_counts'},key=first['id'])
    r=second['turns'][-1]['result']
    assert r['observations'] and any('不能隐式重标' in w for w in r['warnings'])
    assert all(m['assessment']['status']=='needs_information' for m in r['recommendations'])

def test_consultation_store_rolls_back_and_releases_connections(tmp_path):
    import sqlite3
    from biopack.web.store import Store
    store=Store(tmp_path/'store')
    with pytest.raises(RuntimeError):
        with store.connect() as db:
            db.execute("INSERT INTO library_organization VALUES ('uncommitted','{}',0)")
            raise RuntimeError('abort transaction')
    assert store.library_metadata()=={}
    with pytest.raises(sqlite3.ProgrammingError):db.execute('SELECT 1')
    # A closed transaction must not retain a Windows file handle.
    store.path.rename(store.path.with_suffix('.closed'))
