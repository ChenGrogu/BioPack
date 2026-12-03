"""Reuse export regression fixtures; not scientific/container evidence."""
from pathlib import Path
import io,json,tarfile
import pytest
from biopack.common import read_json,write_json,sha256
from evaluation.tests.test_library import library,bundle
from evaluation.tests.test_benchmark_studies import payload


def reuse_case(library):
    client,app,root,_=library
    study=client.post('/api/benchmark-studies',json=payload()).json()
    study=client.post('/api/benchmark-studies/'+study['id']+'/build').json()
    job=study['build_jobs'][0];base=app.state.store.root/'jobs'/job;out=base/'output'
    out.mkdir(parents=True)
    prior=app.state.store.root/'previous';prior.mkdir()
    path=bundle(prior);b=read_json(path);b['assets']=[];b['tool']['original_entrypoint']='fixture.call'
    b['tool']['source']={'snapshots':[{'original':'https://github.com/example/alpha'}]}
    image=path.parent/'image.docker.tar';image.write_bytes(b'fixture, not a real image')
    b['artifacts']['docker_archive']={'status':'passed','path':image.name,'sha256':sha256(image)}
    write_json(path,b)
    from biopack.packaging.delivery import prepare_delivery
    prepare_delivery(path)
    req=base/'inputs/request.json';write_json(req,{'contract_id':b['contract_id']})
    actual=out/'methods/reused/reuse-1/test-0';actual.mkdir(parents=True)
    (actual/'core.tsv').write_text('fixture')
    write_json(actual/'result.json',{'status':'passed','image_id':b['image_id'],'tool':b['tool']['tool_id'],'contract_id':b['contract_id'],
        'outputs':{'core':{'path':'core.tsv','sha256':sha256(actual/'core.tsv')}}})
    write_json(actual/'provenance.json',{'request_sha256':sha256(req)})
    reuse={'status':'reused_capability','docker':'passed','bundle':str(path),'bundle_sha256':sha256(path),'image_id':b['image_id'],
        'contract_id':b['contract_id'],'tool_id':b['tool']['tool_id'],'request_hashes':[sha256(req)],
        'attempts':[{'status':'passed','bundle':str(path),'image_id':b['image_id'],'tests':[
            {'status':'passed','request':str(req),'request_sha256':sha256(req),'output':str(actual)}]}]}
    state={'capabilities':{'reused':{'status':'passed','reused_bundle':str(path),'reuse':reuse}}}
    write_json(out/'state.json',state);app.state.store.update(job,'passed',{})
    return study,path,out,state


def test_export_reused_bundle_with_distinct_current_validation(library):
    client,*_=library;study,path,out,state=reuse_case(library);original=sha256(path)
    url='/api/benchmark-studies/'+study['id']
    rows=client.get(url).json()['deliveries'];assert len(rows)==1
    row=rows[0];assert row['delivery_origin']=='reused_bundle'
    assert row['current_job_validation']['docker']=='passed'
    assert row['current_job_validation']['build']=='not_run' and row['current_job_validation']['scientific_fidelity']=='not_run'
    assert row['current_job_validation']['request_hashes']!=row['validation']['request_hashes']
    response=client.get(url+'/export');assert response.status_code==200,response.text
    with tarfile.open(fileobj=io.BytesIO(response.content)) as tar:
        m=json.load(tar.extractfile('method-set.json'))
        b=m['deliveries'][0];assert b['delivery_origin']=='reused_bundle'
        assert tar.extractfile(b['bundle']).read()==path.read_bytes()
        assert b'reuse is not a new build' in tar.extractfile(str(Path(b['bundle']).parent.as_posix())+'/README.md').read()
    assert sha256(path)==original
    state['capabilities']['duplicate']=state['capabilities']['reused'];write_json(out/'state.json',state)
    assert len(client.get(url).json()['deliveries'])==1


@pytest.mark.parametrize('problem',['failed','hash','outside','identity','interface','tests','request','result','output','test_path'])
def test_unverified_or_changed_reuse_is_not_exported(library,problem):
    client,app,root,_=library;study,path,out,state=reuse_case(library)
    cap=state['capabilities']['reused'];reuse=cap['reuse'];test=reuse['attempts'][0]['tests'][0]
    if problem=='failed':cap['status']='failed'
    elif problem=='hash':reuse['bundle_sha256']='0'*64
    elif problem=='outside':
        outside=root/'outside.json';outside.write_bytes(path.read_bytes());reuse['bundle']=cap['reused_bundle']=str(outside)
    elif problem=='identity':reuse['image_id']='sha256:'+'b'*64
    elif problem=='interface':
        b=read_json(path);b['contract_id']='different/interface@1.0.0';write_json(path,b);reuse.update(contract_id=b['contract_id'],bundle_sha256=sha256(path))
    elif problem=='tests':reuse['attempts']=[]
    elif problem=='request':Path(test['request']).write_text('{}')
    elif problem=='result':write_json(Path(test['output'])/'result.json',{'status':'failed'})
    elif problem=='output':(Path(test['output'])/'core.tsv').write_text('changed')
    elif problem=='test_path':test['output']=str(root)
    write_json(out/'state.json',state)
    url='/api/benchmark-studies/'+study['id']
    assert client.get(url).json()['deliveries']==[]
    assert client.get(url+'/export').status_code==422
