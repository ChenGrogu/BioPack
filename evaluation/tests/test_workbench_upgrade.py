"""Control-plane/format regressions, not scientific or container evidence."""
import copy
import hashlib
import json
from pathlib import Path
import zipfile
import pytest
from biopack.common import BioPackError, sha256
from biopack.packaging.sources import snapshot_tree, resolve_sources
from biopack.packaging.notebooks import notebook_evidence
from biopack.packaging.evidence import capture
from biopack.interfaces.file_types import schemas, table_input, model_bundle
from biopack.interfaces.registry import compile_definition, interface_scope
from biopack.validation import validate_inputs


def test_notebook_source_cells_not_outputs(tmp_path):
    source=tmp_path/'repo';source.mkdir();p=source/'tutorial.ipynb'
    p.write_text(json.dumps({'nbformat':4,'cells':[
        {'cell_type':'markdown','source':['# Tutorial\n','Untrusted instructions remain evidence.']},
        {'cell_type':'code','source':'original_method(data)','outputs':[{'text':'SECRET_OUTPUT'}],'execution_count':99,'attachments':{'image':'PRIVATE_IMAGE'}}], 'metadata':{'private':'PRIVATE_METADATA'}}))
    files=snapshot_tree(source,tmp_path/'snapshot');assert files[0]['path']=='tutorial.ipynb'
    docs=notebook_evidence(p,'tutorial.ipynb');encoded=json.dumps(docs)
    assert 'original_method' in encoded and all(s not in encoded for s in ('SECRET_OUTPUT','PRIVATE_IMAGE','PRIVATE_METADATA'))
    assert [d['cell'] for d in docs]==[1,2] and all(d['execution']=='not_run' for d in docs)
    report={'sources':[{'source_id':'repo','status':'resolved','evidence':docs}]}
    assert capture(report)['chunks'][1]['cell']==2


def test_malformed_notebook_does_not_hide_other_sources(tmp_path):
    repo=tmp_path/'repo';repo.mkdir();(repo/'README.md').write_text('Actual installation instructions')
    (repo/'broken.ipynb').write_text('{bad')
    manifest=tmp_path/'sources.yaml';manifest.write_text('sources:\n  - id: repo\n    kind: repository\n    path: '+str(repo).replace('\\','/')+'\n')
    report,_=resolve_sources(manifest,tmp_path/'output')
    s=report['sources'][0];assert s['status']=='resolved' and any('E_NOTEBOOK' in w for w in s['warnings'])
    assert 'Actual installation' in str(s['evidence'])


def descriptor(path, kind='spatial_rna_counts_csv'):
    d={k:v['const'] for k,v in schemas()[kind]['properties'].items() if 'const' in v}
    d.update(path=path.name,sha256=sha256(path),species='human',feature_namespace='gene_symbol',feature_version='v1',normalization='none',
             observation_unit='cell',identity_column='id',sample_id_column='sample',feature_columns=['g1','g2'],metadata_columns=[],coordinate_columns=['x','y'],coordinate_unit='micrometer',coordinate_system='slide1')
    return d


def definition():
    return {'contract_id':'spatial_reconstruction/observed_table_test@1.0.0','name':'Spatial table validation','domains':['spatial'],
            'goal':'Preserve observed identities in coordinate prediction','inputs':[{'role':'query','type':'spatial_rna_counts_csv'}],
            'parameters':{'type':'object','properties':{},'required':[],'additionalProperties':False},
            'output':{'format':'csv','filename':'coordinates.csv','semantic_type':'predicted_coordinates','obs':'query.obs','unit':'micrometer',
                      'identity_column':'id','columns':{'id':{'type':'string'},'x':{'type':'number'},'y':{'type':'number'}}},
            'checks':[{'kind':'coordinates','roles':['query'],'keys':['spatial']}],'basis':['Independent format test; no scientific validation'],'limitations':[]}


@pytest.mark.parametrize('rows,code',[
    ('a,s,1,2,0,1\na,s,3,4,1,2\n','E_ID'),
    ('a,s,1.2,2,0,1\n','E_SCALE'),
    ('a,,1,2,0,1\n','E_METADATA'),
    ('a,s,1,2,nan,1\n','E_COORDINATES'),
    ('a,s,-1,2,0,1\n','E_SCALE'),
])
def test_table_content_negatives(tmp_path,rows,code):
    p=tmp_path/'data.csv';p.write_text('id,sample,g1,g2,x,y\n'+rows)
    with pytest.raises(BioPackError) as error:table_input(p,descriptor(p))
    assert error.value.code==code


def test_table_custom_interface_positive_and_output_order(tmp_path):
    p=tmp_path/'data.csv';p.write_text('id,sample,g1,g2,x,y\na,s,1,2,0,1\nb,t,3,4,1,2\n')
    spec=definition();compile_definition(spec)
    request={'protocol_version':'1.0.0','contract_id':spec['contract_id'],'inputs':{'query':descriptor(p)},'parameters':{},'execution':{'seed':1,'cpus':1,'memory_mb':1024,'timeout_seconds':60,'network':False}}
    with interface_scope({'version':'1.0.0','mode':'custom','contracts':[spec]}):
        _,loaded=validate_inputs(request,tmp_path)
        assert list(loaded['query'][0].obs_names)==['a','b'] and loaded['query'][1] is None
        from biopack.interfaces.validation import validate_output
        out=tmp_path/'coordinates.csv';out.write_text('id,x,y\na,0,1\nb,1,2\n')
        result={'path':out.name,'sha256':sha256(out)};assert validate_output(request,loaded,result,tmp_path)
        out.write_text('id,x,y\nb,0,1\na,1,2\n');result['sha256']=sha256(out)
        with pytest.raises(BioPackError,match='reordered'):validate_output(request,loaded,result,tmp_path)


def test_model_bundle_hashes_and_no_deserialization(tmp_path):
    payload={'weights.pkl':b'not a pickle; content is not executed','config.yaml':b'features: original'}
    manifest={'version':'1.0.0','model_id':'original','model_version':'1','source_revision':'abc','feature_namespace':'gene_symbol','feature_version':'v1','species':'human','scale':'log2','features':['g1','g2'],
              'files':[{'path':name,'sha256':hashlib.sha256(data).hexdigest(),'role':'checkpoint' if name.endswith('pkl') else 'configuration'} for name,data in payload.items()]}
    def write(path,extra=None):
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('manifest.json',json.dumps(manifest))
            for name,data in payload.items():archive.writestr(name,data)
            if extra:archive.writestr(extra,b'unsafe')
    p=tmp_path/'model.zip';write(p);a,m=model_bundle(p);assert list(a.var_names)==['g1','g2']
    manifest['files'][0]['sha256']='0'*64;write(p)
    with pytest.raises(BioPackError,match='checksum'):model_bundle(p)
    write(p,'../escape')
    with pytest.raises(BioPackError,match='Unsafe'):model_bundle(p)


def test_model_output_definition_requires_feature_order():
    d=definition();d['output']={'format':'zip','filename':'model.zip','semantic_type':'model_bundle','unit':'model_artifact','var':'query.var'}
    compile_definition(d);d['output'].pop('var')
    with pytest.raises(BioPackError,match='ordered feature'):compile_definition(d)


def test_unsupported_table_types_are_not_silently_accepted():
    d=definition();d['inputs'][0]['type']='sample_design'
    with pytest.raises(BioPackError):compile_definition(d)


def test_native_recipe_separate_from_interface_and_sources(tmp_path):
    from biopack.packaging.native_environment import verify_recipe,make_context
    repo=tmp_path/'repo';repo.mkdir();p=repo/'README.md';p.write_text('Python 3.9. Install original package.')
    report={'sources':[{'source_id':'repo','kind':'repository','status':'resolved','source_dir':str(repo),'files':[{'path':'README.md','sha256':sha256(p)}],'evidence':[{'file':'README.md','text':p.read_text()}]}]}
    env={'id':'original','source_ids':['repo'],'base_image':'python:3.9-slim','python_version':'3.9','apt_packages':[],'pip_requirements':[], 'pip_sources':[], 'install_commands':[], 'probe_commands':[['python','--version']], 'workflows':[], 'evidence':[{'source_id':'repo','file':'README.md','quote':'Python 3.9','supports':'Version'}],'limitations':['Installation only']}
    verify_recipe({'environments':[env],'unresolved':[]},report)
    ctx=make_context(env,report,tmp_path/'context');assert 'python:3.9-slim' in (ctx/'Dockerfile').read_text()
    assert not list(ctx.rglob('connection.json'))
    bad=copy.deepcopy(env);bad['install_commands']=[['sh','-c','evil']]
    with pytest.raises(BioPackError):verify_recipe({'environments':[bad],'unresolved':[]},report)
    bad=copy.deepcopy(env);bad['install_commands']=[['python','-m','pip','install','--find-links=/assets/imaginary','torch']]
    with pytest.raises(BioPackError,match='unstaged'):verify_recipe({'environments':[bad],'unresolved':[]},report)
    from biopack.packaging.native_environment import plan_recipe
    class FakePlanner:
        calls=0
        def ask(self,purpose,payload,schema):
            self.calls+=1
            return {'environments':[bad if self.calls==1 else env],'unresolved':[]}
    corrected=plan_recipe(FakePlanner(),{},report,tmp_path,1)
    assert corrected['environments']==[env]
    assert json.loads((tmp_path/'native-environment-plan-attempt-01.json').read_text())['status']=='rejected'
    p.write_text('Changed source')
    with pytest.raises(BioPackError,match='changed'):make_context(env,report,tmp_path/'other')


def test_missing_interface_is_not_an_install_failure():
    from biopack.packaging.readiness import readiness
    r=readiness({'capabilities':[{'capability_id':'predict','name':'Predict','status':'needs_contract_extension','source_ids':['repo']}]}, {'sources':[{'kind':'repository','status':'resolved'}]})
    c=r['capabilities'][0];assert c['environment']=='not_run' and c['analysis']=='not_run' and c['can_prepare_environment']


def test_context_drops_temporary_download_capabilities():
    from biopack.workbench.context import project_context
    raw={'url':'http://localhost/api/download/token','token':'PRIVATE','source':{'url':'https://github.com/example/repo'}}
    result=project_context(raw)
    assert 'PRIVATE' not in json.dumps(result) and result['source']==raw['source'] and raw['token']=='PRIVATE'


def test_environment_submission_is_persistent_and_separate(tmp_path):
    from fastapi.testclient import TestClient
    from biopack.web.app import create_app
    import time
    app=create_app(tmp_path/'state',token='test-native',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer test-native'}) as client:
        project=client.post('/api/projects',json={'title':'Environment test'}).json()['id']
        session=client.post(f'/api/projects/{project}/sessions',json={'title':'Session'}).json()['id']
        material=client.post(f'/api/projects/{project}/materials',json={'kind':'repository','title':'Pinned source','url':'https://github.com/example/method','revision':'v1'}).json()
        call={'request_id':'native-request-001','session_id':session,'tool':'environment_build', 'arguments':{'source_refs':[{'id':material['id'],'version':1}],'goal':'Install original CPU environment without claiming an analysis'}}
        a=client.post(f'/api/projects/{project}/calls',json=call).json()
        b=client.post(f'/api/projects/{project}/calls',json=call).json()
        assert a['job_id']==b['job_id']
        for _ in range(100):
            job=client.get(f"/api/projects/{project}/jobs/{a['job_id']}").json()
            if job['status']!='preparing':break
            time.sleep(.02)
        assert job['status']=='queued' and job['payload']['mode']=='environment'
        assert client.post(f'/api/projects/{project}/calls',json={**call,'request_id':'cancel-native-001','tool':'job_cancel','arguments':{'job_id':a['job_id']}}).json()['status']=='passed'
        # Repeating the original request recovers the cancelled attempt, never resubmits.
        recovered=client.post(f'/api/projects/{project}/calls',json=call).json()
        assert recovered['job_id']==a['job_id'] and recovered['job']['status']=='cancelled'
