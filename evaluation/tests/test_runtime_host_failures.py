"""Control-plane fault injection; these are not container analysis results."""
from types import SimpleNamespace
from pathlib import Path
import pytest
from biopack.common import write_json,read_json


@pytest.mark.parametrize('exit_code,expected',[(125,'E_RUNTIME_HOST'),(127,'E_EXECUTION')])
def test_launch_failure_is_distinguished_from_entrypoint_failure(tmp_path,monkeypatch,exit_code,expected):
    from biopack import execution
    request=tmp_path/'request.json'
    write_json(request,{'contract_id':'cell_qc/rna_counts@1.0.0','inputs':{},'parameters':{},'execution':{'cpus':1,'memory_mb':512,'timeout_seconds':10}})
    monkeypatch.setenv('BIOPACK_JOB_ROOT',str(tmp_path/'jobs'))
    monkeypatch.setattr(execution,'validate_inputs',lambda *a:({},{}))
    monkeypatch.setattr(execution.shutil,'which',lambda _: 'docker')
    monkeypatch.setattr(execution.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=0,stdout='sha256:test'))
    class Process:
        def __init__(self,cmd,stdout,**kwargs):stdout.write('injected launch/entrypoint failure\n')
        def wait(self,**kwargs):return exit_code
    monkeypatch.setattr(execution.subprocess,'Popen',Process)
    result=execution.run('fixture',request,tmp_path/'out','docker','fixture:image',tool_record={'contract_id':'cell_qc/rna_counts@1.0.0','assets':[]})
    assert result['status']=='failed' and result['errors'][0]['code']==expected
    assert 'injected' in (tmp_path/'out/logs/runtime.log').read_text()


@pytest.mark.parametrize('failure_stage',['launch','missing_build_context'])
def test_host_failure_stops_model_repairs_and_subsequent_generation(tmp_path,monkeypatch,failure_stage):
    from biopack.packaging import controller
    from biopack import method_docs
    manifest=tmp_path/'sources.yaml';manifest.write_text('sources: []')
    request=tmp_path/'request.json';write_json(request,{})
    caps=[{'capability_id':key,'name':key,'status':'matched','contract_id':'cell_qc/rna_counts@1.0.0','environment':{'python':'3.11','pip':[]},'required_assets':[],'source_ids':[],'evidence':[]} for key in ('first','second')]
    class Model:
        def __init__(self,*a):self.usage={'calls':[],'cost':None}
    monkeypatch.setattr(controller,'Model',Model)
    monkeypatch.setattr(controller,'resolve_sources',lambda *a:({'sources':[]},{}))
    monkeypatch.setattr(controller,'select_evidence',lambda m,s,g:s)
    monkeypatch.setattr(controller,'discover',lambda *a:{'capabilities':caps})
    monkeypatch.setattr(controller,'environment_plan',lambda *a:{})
    monkeypatch.setattr(controller,'test_requests',lambda *a:[request])
    monkeypatch.setattr(controller,'prepare_assets',lambda *a:None)
    monkeypatch.setattr(controller,'check_build_storage',lambda *a:{'status':'passed'})
    monkeypatch.setattr(method_docs,'write_manual',lambda *a:None)
    monkeypatch.setattr(controller.subprocess,'check_output',lambda *a,**k:'[{"Id":"sha256:fixture","Size":1}]')
    monkeypatch.setattr(controller.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=0,stdout='directory metadata',stderr=''))
    if failure_stage=='missing_build_context':
        monkeypatch.setattr(controller.subprocess,'wsl_distribution',lambda:'isolated-test-distro')
    from biopack.packaging import execution_context
    monkeypatch.setattr(execution_context,'measured_base',lambda image:None)
    generated=[]
    def generate(model,cap,*args):
        generated.append(cap['capability_id']);return {'pip_requirements':[]}
    monkeypatch.setattr(controller,'generate',generate)
    def context(path,*args):
        path.mkdir(parents=True);(path/'generated_adapter.py').write_text('# fixture; never executed');return {}
    monkeypatch.setattr(controller,'make_context',context)
    def process(command,log,*args):
        if failure_stage=='missing_build_context' and command[:2]==['docker','build']:
            path=controller.subprocess.linux_path(str(Path(command[-1]).resolve()))
            log.write_text('ERROR: failed to build: unable to prepare context: path "'+path+'" not found')
            return {'returncode':1}
        if log.suffix=='.json':write_json(log,{'status':'passed'})
        else:log.write_text('fixture build')
        return {'returncode':0}
    monkeypatch.setattr(controller,'process',process)
    monkeypatch.setattr(controller,'run',lambda *a,**k:{'status':'failed','errors':[{'code':'E_RUNTIME_HOST','message':'injected mount fault'}]})
    result=controller.package(manifest,tmp_path/'out')
    assert generated==['first']
    assert result['status']=='blocked' and result['runtime_blocked']
    assert all(c['status']=='blocked' for c in result['capabilities'].values())
    assert result['capabilities']['first']['attempts'][0]['status']=='failed'
    assert result['capabilities']['second']['automatic_generation'] is False
    diagnostics=read_json(tmp_path/'out/diagnostics.json')
    assert any(b['kind']=='runtime_host' for b in diagnostics['blockers'])


def test_storage_margin_records_and_rejects_full_drive(tmp_path,monkeypatch):
    from biopack.packaging import resources
    from biopack.common import BioPackError
    monkeypatch.setattr(resources.shutil,'disk_usage',lambda p:SimpleNamespace(free=100))
    with pytest.raises(BioPackError,match='storage-preflight'):
        resources.check_build_storage(tmp_path,{'minimum_build_free_bytes':101})
    receipt=read_json(tmp_path/'storage-preflight.json')
    assert receipt['status']=='blocked' and receipt['checks'][0]['free_bytes']==100
    assert resources.check_build_storage(tmp_path,{'minimum_build_free_bytes':100})['status']=='passed'
