"""Software guard tests only. These never count as container experiment evidence."""
from contextlib import nullcontext
from pathlib import Path
import pytest
from biopack.common import ROOT, BioPackError, read_json, write_json, sha256
from biopack import study


@pytest.fixture(autouse=True)
def isolated_operator(tmp_path, monkeypatch):
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY',str(tmp_path/'no-registry.json'))
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG',str(tmp_path/'no-runtime.json'))
    monkeypatch.setenv('BIOPACK_JOB_ROOT',str(tmp_path/'jobs'))


def manifest(tmp_path):
    protocol=tmp_path/'protocol.json'
    write_json(protocol,{'selection_fixed_before_run':True,'metrics_fixed_before_run':True,'data_kind':'published_real_data','limits':{'cpus':4,'memory_mb':16384,'timeout_seconds':3600},'limitations':['software tests; no analysis claim']})
    receipt=tmp_path/'preparation.json';write_json(receipt,{'data':'public pasilla development fixture'})
    p=tmp_path/'manifest.json'
    method=dict(id='unavailable',family='example',contract_id='differential_expression/bulk_counts@1.0.0',state='blocked',reason='Unit-test missing runtime',bundle=None,fixed_tool=None,image_id=None,sif=None,oci_archive=None,conversion_receipt=None,phase='initial')
    write_json(p,dict(study_id='test',stage='development_full_scale',protocol=str(protocol),methods=[method],datasets=[dict(id='d1',contract_id=method['contract_id'],request=str(ROOT/'examples/data/real/bulk-rna.json'),cohort='pasilla',phase='initial',preparation_receipt=str(receipt))],runtimes=[dict(id='docker',backend='docker',helper_image=None)],metrics={}))
    return p


def test_unavailable_candidate_not_dropped_or_run(tmp_path,monkeypatch):
    p=manifest(tmp_path);d=read_json(p);d['methods'].append({**d['methods'][0],'id':'not_built','state':'failed','reason':'Build failure'})
    d['datasets'].append({**d['datasets'][0],'id':'d2','phase':'added_dataset'});write_json(p,d)
    lock=tmp_path/'lock.json';study.freeze(p,lock)
    monkeypatch.setattr(study.process,'runtime_session',nullcontext)
    monkeypatch.setattr(study,'run',lambda *a,**k:pytest.fail('Unavailable candidate must not execute'))
    result=study.execute(lock,tmp_path/'out');report=read_json(tmp_path/'out/report.json')
    assert result['planned']==result['completed']==4 and result['passed']==0
    assert len(report['runs'])==4 and report['fidelity']=='not_run'
    assert all(r['metrics'] is None for r in report['runs'])


@pytest.mark.parametrize('change',['duplicate','path_id','budget','not_fixed','synthetic'])
def test_rejects_invalid_protocol(tmp_path,change):
    p=manifest(tmp_path);d=read_json(p);protocol=read_json(d['protocol'])
    if change=='duplicate':d['methods']*=2
    elif change=='path_id':d['datasets'][0]['id']='../escape'
    elif change=='budget':protocol['limits']['memory_mb']=128
    elif change=='not_fixed':protocol['selection_fixed_before_run']=False
    else:protocol['data_kind']='synthetic'
    write_json(d['protocol'],protocol);write_json(p,d)
    with pytest.raises(BioPackError):study.freeze(p,tmp_path/'lock.json')


def test_protocol_tamper_and_no_overwrite(tmp_path):
    p=manifest(tmp_path);lock=tmp_path/'lock.json';study.freeze(p,lock)
    with pytest.raises(BioPackError,match='fresh lock'):study.freeze(p,lock)
    protocol=Path(read_json(p)['protocol']);protocol.write_text('{}')
    with pytest.raises(BioPackError,match='frozen file'):study.execute(lock,tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_hidden_labels_cannot_alias_method_inputs(tmp_path):
    p=manifest(tmp_path);d=read_json(p);request=Path(d['datasets'][0]['request']);matrix=request.parent/read_json(request)['inputs']['matrix']['path']
    d['metrics'][d['datasets'][0]['contract_id']]={'entrypoint':'biopack.arena_metrics:differential_summary','parameters':{'alpha':0.05},'assets':{'labels':{'path':str(matrix),'sha256':sha256(matrix)}}};write_json(p,d)
    with pytest.raises(BioPackError,match='Evaluation truth'):study.freeze(p,tmp_path/'lock.json')


def test_method_identity_mismatch_rejected_before_execution(tmp_path):
    p=manifest(tmp_path);d=read_json(p);tool=tmp_path/'tool.json'
    write_json(tool,{'tool_id':'invalid','contract_id':'cell_annotation/reference_transfer@1.0.0'})
    d['methods'][0].update(state='delivered',fixed_tool=str(tool),image_id='sha256:'+'a'*64);write_json(p,d)
    with pytest.raises(BioPackError,match='interface'):study.freeze(p,tmp_path/'lock.json')
