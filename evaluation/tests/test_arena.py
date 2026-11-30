import copy
from pathlib import Path
import pytest
from biopack.common import BioPackError, read_json, write_json, sha256, ROOT
from biopack.arena import freeze, verify, execute
from biopack.arena_metrics import differential_summary


def manifest(tmp_path):
    p=tmp_path/'arena.json'
    write_json(p,{'arena_id':'test','stage':'development_pilot',
        'contract_id':'differential_expression/bulk_counts@1.0.0',
        'methods':[{'id':'de','tool':'pydeseq2-rna'}],
        'datasets':[{'id':'input','request':str(ROOT/'examples/data/real/bulk-rna.json')}],
        'runtimes':[{'id':'docker','backend':'docker','image':'sha256:'+'a'*64}],
        'metric':{'entrypoint':'biopack.arena_metrics:differential_summary','parameters':{'alpha':0.05}}})
    return p


@pytest.fixture(autouse=True)
def isolated_registry(tmp_path,monkeypatch):
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY',str(tmp_path/'no-registry.json'))


@pytest.mark.parametrize('mutation', ['mutable_tag','duplicate','mismatch','path_id','formal'])
def test_rejects_invalid_plan(tmp_path,mutation):
    p=manifest(tmp_path);m=read_json(p)
    if mutation=='mutable_tag':m['runtimes'][0]['image']='image:latest'
    if mutation=='duplicate':m['methods']*=2
    if mutation=='mismatch':m['methods'][0]['tool']='scanpy-qc'
    if mutation=='path_id':m['datasets'][0]['id']='../escape'
    if mutation=='formal':m['stage']='heldout'
    write_json(p,m)
    with pytest.raises(BioPackError):freeze(p,tmp_path/'lock.json')


def test_freeze_tamper_and_no_overwrite(tmp_path):
    p=manifest(tmp_path);dest=tmp_path/'lock.json';freeze(p,dest)
    with pytest.raises(BioPackError):freeze(p,dest)
    m=read_json(p);m['metric']['parameters']['alpha']=0.2;write_json(p,m)
    with pytest.raises(BioPackError,match='Frozen file changed'):verify(read_json(dest))


def test_blocked_runtime_preserves_denominator(tmp_path,monkeypatch):
    import subprocess
    p=manifest(tmp_path);lock=tmp_path/'lock.json';freeze(p,lock)
    monkeypatch.setattr('biopack.arena.process.run',lambda *a,**k:subprocess.CompletedProcess(a[0],1,'','offline test'))
    monkeypatch.setattr('biopack.arena.run',lambda *a,**k:pytest.fail('Must not analyze with unavailable runtime'))
    r=execute(lock,tmp_path/'run')
    assert r['coverage']['planned_runs']==r['coverage']['blocked']==1
    assert r['runs'][0]['metrics'] is None and not r['runs'][0]['execution_requested']
    assert r['algorithm_ranking'] is None
    with pytest.raises(BioPackError):execute(lock,tmp_path/'run')


def test_runtime_discovery_failure_is_blocked_not_analysis(tmp_path,monkeypatch):
    import subprocess
    p=manifest(tmp_path);dest=tmp_path/'lock.json';freeze(p,dest)
    monkeypatch.setattr('biopack.arena.process.run',lambda *a,**k:subprocess.CompletedProcess(a[0],0,'available',''))
    def missing(*a,**k):raise BioPackError('E_RUNTIME_MISSING','Missing runtime')
    monkeypatch.setattr('biopack.arena.run',missing)
    row=execute(dest,tmp_path/'run')['runs'][0]
    assert row['status']=='blocked' and row['execution_requested'] and row['analysis_started'] is False


@pytest.mark.parametrize('error,expected_calls,expected_status',[('E_RUNTIME_HOST',1,'blocked'),('E_EXECUTION',4,'failed')])
def test_host_launch_circuit_breaker_not_triggered_by_method_failure(tmp_path,monkeypatch,error,expected_calls,expected_status):
    import subprocess
    p=manifest(tmp_path);m=read_json(p)
    m['methods'].append({'id':'de2','tool':'edger-rna'})
    m['datasets'].append({'id':'input2','request':m['datasets'][0]['request']})
    write_json(p,m);lock=tmp_path/'lock.json';freeze(p,lock)
    monkeypatch.setattr('biopack.arena.process.run',lambda *a,**k:subprocess.CompletedProcess(a[0],0,'available',''))
    calls=[]
    def failed(*a,**k):
        calls.append(a)
        return {'status':'failed','errors':[{'code':error,'message':'injected unit-test failure'}]}
    monkeypatch.setattr('biopack.arena.run',failed)
    report=execute(lock,tmp_path/'run')
    assert len(calls)==expected_calls
    assert report['coverage'][expected_status]==4
    assert all(row['metrics'] is None for row in report['runs'])
    if expected_status=='blocked':
        assert all(row['analysis_started'] is False for row in report['runs'])
        assert sum(row['execution_requested'] for row in report['runs'])==1


def test_evaluator_assets_are_pinned_and_not_method_arguments(tmp_path,monkeypatch):
    import subprocess
    p=manifest(tmp_path);m=read_json(p)
    truth=tmp_path/'truth.tsv';truth.write_text('evaluator-only-fixture',encoding='utf-8')
    m['metric']['assets']={'truth':{'path':str(truth),'sha256':sha256(truth)}}
    write_json(p,m);lock=tmp_path/'lock.json';freeze(p,lock)
    monkeypatch.setattr('biopack.arena.process.run',lambda *a,**k:subprocess.CompletedProcess(a[0],0,'available',''))
    def run(*args,**kwargs):
        assert 'truth' not in str(args) and 'truth' not in str(kwargs)
        write_json(Path(args[2])/'result.json',{'status':'unit-test'})
        return {'status':'passed','tool':'pydeseq2-rna','version':read_json(lock)['methods'][0]['record']['version'],'outputs':{'core':{}}}
    monkeypatch.setattr('biopack.arena.run',run)
    monkeypatch.setattr('biopack.arena.validate_output',lambda *a:None)
    def metric(*args,assets):
        assert assets['truth']['sha256']==sha256(truth)
        return {'fixture':True}
    monkeypatch.setattr('biopack.arena.plugin',lambda entry:metric)
    assert execute(lock,tmp_path/'run')['coverage']['passed']==1
    truth.write_text('tampered',encoding='utf-8')
    with pytest.raises(BioPackError,match='Frozen file changed'):verify(read_json(lock))


@pytest.mark.parametrize('kind',['input','copy','bad_hash'])
def test_evaluator_asset_cannot_be_an_input_or_have_wrong_checksum(tmp_path,kind):
    import shutil
    p=manifest(tmp_path);m=read_json(p)
    request=Path(m['datasets'][0]['request']);req=read_json(request)
    item=next(iter(req['inputs'].values()));source=(request.parent/item['path']).resolve()
    asset=source
    if kind in ('copy','bad_hash'):
        asset=tmp_path/'truth.dat';shutil.copyfile(source,asset)
    m['metric']['assets']={'truth':{'path':str(asset),'sha256':sha256(asset) if kind!='bad_hash' else 'f'*64}}
    write_json(p,m)
    with pytest.raises(BioPackError):freeze(p,tmp_path/'lock.json')


def test_reject_sif_with_different_oci_source(tmp_path):
    import tarfile,io,json,hashlib
    p=manifest(tmp_path);m=read_json(p)
    archive=tmp_path/'test.tar'; config=b'{}'; descriptor=json.dumps([{'Config':'config.json'}]).encode()
    with tarfile.open(archive,'w') as stream:
        for name,raw in [('manifest.json',descriptor),('config.json',config)]:
            info=tarfile.TarInfo(name);info.size=len(raw);stream.addfile(info,io.BytesIO(raw))
    # These bytes are only a unit-test fixture, never a claimed built SIF.
    sif=tmp_path/'fixture.sif';sif.write_bytes(b'unit-test-fixture')
    receipt=tmp_path/'receipt.json';write_json(receipt,{'sif':{'sha256':sha256(sif)},'docker_archive':{'sha256':sha256(archive)}})
    m['runtimes'].append({'id':'sif','backend':'singularity','image':str(sif),'oci_archive':str(archive),'conversion_receipt':str(receipt)})
    write_json(p,m)
    with pytest.raises(BioPackError,match='same OCI source'):freeze(p,tmp_path/'bad-lock.json')
    m['runtimes'][0]['image']='sha256:'+hashlib.sha256(config).hexdigest();write_json(p,m)
    freeze(p,tmp_path/'matched-lock.json')


def test_reader_rejects_feature_reordering_and_missing_stats(tmp_path):
    from types import SimpleNamespace
    import pandas as pd
    req={'parameters':{'alpha':0.05,'contrast':{'numerator':'A','denominator':'B'}}}
    data={'matrix':(SimpleNamespace(var_names=['a','b']),None)}
    frame=pd.DataFrame({'feature_id':['a','b'],'effect':[1.,-1.], 'effect_kind':['log2_fold_change']*2,
                        'statistic':[1.,2.],'pvalue':[.001,.8],'padj':[.002,.9],'test_status':['tested']*2})
    path=tmp_path/'core.tsv'
    def result():
        frame.to_csv(path,sep='\t',index=False)
        return {'outputs':{'core':{'path':'core.tsv','sha256':sha256(path),'semantic_type':'differential_features'}}}
    assert differential_summary(req,data,result(),tmp_path,{'alpha':0.05})['significant']==1
    frame['feature_id']=['b','a']
    with pytest.raises(BioPackError):differential_summary(req,data,result(),tmp_path,{'alpha':0.05})
    frame['feature_id']=['a','b'];frame.loc[0,'padj']=float('nan')
    with pytest.raises(BioPackError):differential_summary(req,data,result(),tmp_path,{'alpha':0.05})


def test_oci_index_identity_requires_verified_link_to_config(tmp_path):
    import tarfile, io, json, hashlib
    from biopack.arena import archive_source_ids
    blobs = {}
    def blob(value):
        raw = json.dumps(value).encode(); digest = hashlib.sha256(raw).hexdigest()
        blobs['blobs/sha256/'+digest] = raw
        return {'digest': 'sha256:'+digest}
    config = blob({'architecture':'amd64'})
    manifest = blob({'config':config, 'layers':[]})
    other = blob({'config':{'digest':'sha256:'+'b'*64}, 'layers':[]})
    index = blob({'manifests':[manifest,other]})
    blobs['index.json'] = json.dumps({'manifests':[index]}).encode()
    blobs['manifest.json'] = json.dumps([{'Config':'blobs/sha256/'+config['digest'][7:]}]).encode()
    path = tmp_path/'oci.tar'
    def write():
        with tarfile.open(path,'w') as stream:
            for name,raw in blobs.items():
                info=tarfile.TarInfo(name); info.size=len(raw);stream.addfile(info,io.BytesIO(raw))
    write()
    config_id,ids=archive_source_ids(path)
    assert config_id==config['digest']
    assert ids=={config['digest'],manifest['digest'],index['digest']}
    assert other['digest'] not in ids
    blobs['blobs/sha256/'+manifest['digest'][7:]]=b'{}';write()
    with pytest.raises(BioPackError,match='digest mismatch'):archive_source_ids(path)
