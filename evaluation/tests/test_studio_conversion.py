import json
from pathlib import Path
from concurrent.futures import Future
from zipfile import ZipFile
import pytest
from fastapi.testclient import TestClient
from biopack import process
from biopack.common import BioPackError, sha256, write_json
from biopack.web.app import create_app
from biopack.web.conversions import Conversions,ConversionRequest,ConversionSpec
from biopack.web.store import Store


class DormantPool:
    def submit(self,*args):return Future()
    def shutdown(self,**kwargs):pass


def service(tmp_path):
    store=Store(tmp_path)
    folder=tmp_path/'uploads'/('a'*32);folder.mkdir(parents=True)
    path=folder/'matrix.csv';path.write_text('cell,gene\nc1,1\n',encoding='utf8')
    import hashlib
    store.add_upload({'id':'a'*32,'name':path.name,'size':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    s=Conversions(store,None);s.pool.shutdown(wait=False);s.pool=DormantPool();return s


def test_conversion_idempotency_and_restart(tmp_path):
    s=service(tmp_path);request=ConversionRequest(request_id='b'*32,action='inspect',upload_id='a'*32)
    first=s.submit(request);assert s.submit(request)['id']==first['id']
    with pytest.raises(BioPackError,match='Request ID'):
        s.submit(request.model_copy(update={'action':'convert'}))
    restored=Conversions(s.store,None)
    try:assert restored.get(first['id'])['status']=='interrupted'
    finally:restored.close()


def test_conversion_cancel_cannot_be_overwritten(tmp_path,monkeypatch):
    s=service(tmp_path);monkeypatch.setattr(s,'stop_container',lambda key:None)
    row=s.submit(ConversionRequest(request_id='b'*32,action='inspect',upload_id='a'*32))
    assert s.cancel(row['id'])['status']=='cancelled'
    s.update(row['id'],'passed',{'bad':True})
    assert s.get(row['id'])['status']=='cancelled'
    with pytest.raises(BioPackError):s.files(row['id'])


def conversion_run(tmp_path, monkeypatch, *, fault='', cleanup='rm', fmt='csv'):
    """Simulate worker control and checksum receipts, never invoke Docker."""
    s=service(tmp_path)
    row=s.submit(ConversionRequest(request_id='b'*32,action='convert',upload_id='a'*32,
                                   spec=ConversionSpec(output_format=fmt)))
    key=row['id']
    artifacts=tmp_path/'conversions'/key/'artifacts'
    source_hash=s.store.upload('a'*32)['sha256']
    calls=[]
    monkeypatch.setattr(s,'runtime',lambda:{'image_id':'sha256:'+'a'*64})

    def run(cmd, **kwargs):
        calls.append(cmd[1])
        if cmd[1] in ('create','start') and fault==cmd[1]:
            raise process.TimeoutExpired(cmd,kwargs['timeout'])
        if cmd[1]=='start':
            if fault=='nonzero':
                kwargs['stdout'].write('ValueError: invalid input\n')
                return process.CompletedProcess(cmd,1)
            data=artifacts/'data'
            data.mkdir()
            names=['converted.'+fmt]
            if fmt in ('csv','tsv'):
                names += ['converted.'+fmt+'.metadata.json','companion.h5ad']
            files=[]
            for name in names:
                path=data/name
                path.write_bytes(b'fixture')
                files.append({'path':name,'sha256':sha256(path),'bytes':path.stat().st_size})
            if fault=='checksum':files[0]['sha256']='0'*64
            if fault=='missing_companion':
                (data/'companion.h5ad').unlink()
                files.pop()
            if fault=='extra':(data/'unlisted').write_bytes(b'no')
            if fault!='no_receipt':
                write_json(data/'conversion.json',{'status':'failed' if fault=='receipt' else 'passed',
                    'output_format':fmt, 'source_sha256':'1'*64 if fault=='source' else source_hash,'files':files})
        if cmd[1]==cleanup:raise process.TimeoutExpired(cmd,kwargs['timeout'])
        if cmd[1]=='inspect':
            if cleanup=='absent':return process.CompletedProcess(cmd,1,'','Error: No such object: fixture')
            label='other' if cleanup=='foreign' else key
            return process.CompletedProcess(cmd,0,'f'*64+' '+label+'\n','')
        if cmd[1]=='rm':
            assert cmd[-1]=='f'*64
            if cleanup=='unavailable':return process.CompletedProcess(cmd,1,'','daemon unavailable')
        return process.CompletedProcess(cmd,0)

    monkeypatch.setattr(process,'run',run)
    s.run(key,row['payload'],None)
    return s,s.get(key),artifacts,calls


@pytest.mark.parametrize('fmt',['csv','tsv','h5ad','rds','qs'])
def test_conversion_validates_and_packages_despite_removal_timeout(tmp_path,monkeypatch,fmt):
    s,row,artifacts,calls=conversion_run(tmp_path,monkeypatch,fmt=fmt)
    assert calls==['create','start','inspect','rm']
    assert row['status']=='passed'
    assert row['result']['cleanup']=={'status':'unconfirmed','stage':'rm','error':'TimeoutExpired'}
    with ZipFile(artifacts/'converted-data.zip') as archive:
        assert archive.testzip() is None
        assert set(archive.namelist())=={p.name for p in (artifacts/'data').iterdir()}
    with pytest.raises(BioPackError):s.cancel(row['id'])
    assert s.get(row['id'])['status']=='passed'


@pytest.mark.parametrize('fault',['checksum','no_receipt','receipt','source','missing_companion','extra'])
def test_conversion_cleanup_fault_never_bypasses_validation(tmp_path,monkeypatch,fault):
    s,row,artifacts,calls=conversion_run(tmp_path,monkeypatch,fault=fault)
    assert row['status']=='failed' and row['result']['code']=='E_CONVERSION_OUTPUT'
    assert row['result']['cleanup']['stage']=='rm' and calls.count('rm')==1
    assert not (artifacts/'converted-data.zip').exists()
    with pytest.raises(BioPackError):s.files(row['id'])


@pytest.mark.parametrize('fault',['nonzero','start','create'])
def test_conversion_primary_failure_survives_cleanup_failure(tmp_path,monkeypatch,fault):
    _,row,_,calls=conversion_run(tmp_path,monkeypatch,fault=fault,cleanup='inspect')
    assert row['status']=='failed' and calls.count('inspect')==1 and 'rm' not in calls
    assert ('invalid input' if fault=='nonzero' else fault) in row['result']['message']
    assert row['result']['cleanup']['status']=='unconfirmed'


@pytest.mark.parametrize('cleanup,status',[('foreign','label_mismatch'),('absent','already_absent'),
                                           ('unavailable','unconfirmed'),('normal','removed')])
def test_cleanup_requires_ownership_and_records_failures(tmp_path,monkeypatch,cleanup,status):
    _,row,_,calls=conversion_run(tmp_path,monkeypatch,cleanup=cleanup)
    assert row['result']['cleanup']['status']==status
    assert ('rm' in calls)==(cleanup in ('normal','unavailable'))


def test_cancel_records_cleanup_problem_and_never_exposes_files(tmp_path,monkeypatch):
    s=service(tmp_path)
    row=s.submit(ConversionRequest(request_id='b'*32,action='inspect',upload_id='a'*32))
    key=row['id']
    s.update(key,'running',{})
    def fail(cmd,**kwargs):raise OSError('offline')
    monkeypatch.setattr(process,'run',fail)
    cancelled=s.cancel(key)
    assert cancelled['status']=='cancelled' and cancelled['result']['cleanup']['status']=='unconfirmed'
    s.update(key,'failed',{})
    assert s.get(key)==cancelled
    with pytest.raises(BioPackError):s.files(key)


def test_conversion_prevents_idle_service_shutdown(tmp_path):
    from biopack.desktop_service import auxiliary_pending
    s=service(tmp_path)
    assert not auxiliary_pending(s.store)
    row=s.submit(ConversionRequest(request_id='b'*32,action='inspect',upload_id='a'*32))
    assert auxiliary_pending(s.store)
    s.update(row['id'],'passed',{})
    assert not auxiliary_pending(s.store)


def test_model_mapping_cannot_contain_code():
    with pytest.raises(ValueError):ConversionSpec.model_validate({'shell':'rm -rf /'})
    with pytest.raises(ValueError):ConversionSpec.model_validate({'output_format':'pickle'})


def test_model_semantic_names_match_visible_controls():
    from biopack.web.conversions import plan_schema
    from jsonschema import validate,ValidationError
    fields=plan_schema()['properties']['mapping']['properties']['semantics']['properties']
    validate('raw_counts',fields['scale']);validate('',fields['scale'])
    validate('rna',fields['modality'])
    with pytest.raises(ValidationError):validate('raw counts',fields['scale'])
    with pytest.raises(ValidationError):validate('RNA',fields['modality'])


def test_mixed_table_model_mapping_is_repaired_before_execution():
    from biopack.web.conversions import checked_mapping
    evidence={'format':'csv','columns':['id','namespace','sample1','sample2']}
    class Model:
        calls=0
        def ask(self,purpose,payload,schema):
            self.calls+=1
            if self.calls==2:assert payload['validation_failure']['code']=='E_CONVERSION_MAPPING'
            return {'status':'ready','explanation':'test','questions':[],
                    'mapping':{'id_column':'id','metadata_columns':['namespace'],
                               'feature_columns':[] if self.calls==1 else ['sample1','sample2']}}
    m=Model();r=checked_mapping(m,evidence,{'goal':'test','spec':{},'locale':'en'})
    assert m.calls==2 and r['mapping']['feature_columns']==['sample1','sample2']


def test_mixed_table_repeated_omission_remains_rejected():
    from biopack.web.conversions import checked_mapping,conversion_error
    class Model:
        def ask(self,*a):return {'status':'ready','mapping':{'id_column':'id','metadata_columns':['meta']}}
    with pytest.raises(BioPackError,match='each non-ID'):
        checked_mapping(Model(),{'format':'csv','columns':['id','meta','value']},{'goal':'test','spec':{},'locale':'en'})
    assert conversion_error('w\x00s\x00l warning\nTraceback...\nValueError: Column is missing')=='ValueError: Column is missing (full details: execution.log)'


def test_studio_routes_and_r_uploads(tmp_path):
    app=create_app(tmp_path,token='test-studio',start_worker=False)
    with TestClient(app) as client:
        for route in ('/','/index.html','/workbench.html','/preparation.html'):
            text=client.get(route).text
            assert '/studio.js' in text and 'id="conversion"' in text
            assert 'Advanced tools' not in text and 'Task history' not in text
        assert client.get('/api/conversions').status_code==401
        client.headers['Authorization']='Bearer test-studio'
        for filename in ('matrix.rds','matrix.qs'):
            assert client.post('/api/uploads',files={'file':(filename,b'nonempty')}).status_code==201
        assert client.post('/api/uploads',files={'file':('../matrix.rds',b'nonempty')}).status_code==422
        # Upload acceptance is not an assertion that the file is a valid R object.
        assert client.get('/api/conversions').json()==[]


def test_delivery_includes_scripts_without_controller_paths(tmp_path,monkeypatch):
    from biopack.conversion.delivery import attach
    manifest=tmp_path/'private-runtime.json';manifest.write_text(json.dumps({'image_id':'sha256:'+'f'*64,'docker_archive':'C:/private/state/image.tar','credential':'secret'}))
    monkeypatch.setenv('BIOPACK_CONVERSION_CONFIG',str(manifest))
    output=tmp_path/'delivery';output.mkdir();files=attach(output)
    assert 'convert.py' in files and 'run-formats.py' in files
    cfg=(output/'conversion/runtime.json').read_text()
    assert 'private' not in cfg and 'secret' not in cfg
    assert json.loads(cfg)['image_id']=='sha256:'+'f'*64
