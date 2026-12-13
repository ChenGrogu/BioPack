import hashlib
import io
import json
from pathlib import Path
import tarfile
import pytest
from biopack.market.oci import Store
from biopack.market.catalogue import python_metadata, github_repository
from biopack.market.install import python_series, python_recipe, context_tar, install_one


def archive(path, corrupt=False, unsafe=False):
    config = b'{"architecture":"amd64","os":"linux"}'
    layer = b'example test-only layer'
    blobs = {}
    def descriptor(data, kind):
        identity = hashlib.sha256(data).hexdigest(); blobs[identity] = data
        return {'digest':'sha256:'+identity,'size':len(data),'mediaType':kind}
    manifest = {'schemaVersion':2,'config':descriptor(config,'application/vnd.oci.image.config.v1+json'),
        'layers':[descriptor(layer,'application/vnd.oci.image.layer.v1.tar')]}
    root = descriptor(json.dumps(manifest).encode(),'application/vnd.oci.image.manifest.v1+json')
    with tarfile.open(path,'w') as tar:
        records = {'oci-layout':json.dumps({'imageLayoutVersion':'1.0.0'}).encode(),
            'index.json':json.dumps({'schemaVersion':2,'manifests':[root]}).encode(),
            **{'blobs/sha256/'+h:b for h,b in blobs.items()}}
        if corrupt: records['blobs/sha256/'+next(iter(blobs))] = b'wrong'
        if unsafe: records['../escaped'] = b'bad'
        for name,data in records.items():
            info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    return root


def test_shared_oci_blobs_and_export(tmp_path):
    src=tmp_path/'one.tar';archive(src);store=Store(tmp_path/'store')
    first=store.import_archive(src,'method-a:1');second=store.import_archive(src,'method-b:1')
    assert first['unique_bytes_added']>0 and second['unique_bytes_added']==0
    stats=store.statistics();assert stats['separate_image_blob_bytes']==2*stats['shared_store_blob_bytes']
    store.export_archive('method-a:1',tmp_path/'out.tar')
    other=Store(tmp_path/'other');other.import_archive(tmp_path/'out.tar','restored:1')
    assert other.statistics()['shared_store_blob_bytes']==stats['shared_store_blob_bytes']
    streamed=Store(tmp_path/'streamed')
    result=streamed.import_stream(io.BytesIO(src.read_bytes()),'stream:1')
    assert result['archive_sha256']==hashlib.sha256(src.read_bytes()).hexdigest()
    assert result['archive_bytes']==src.stat().st_size


def test_failed_export_process_cannot_register_stream(tmp_path):
    src=tmp_path/'one.tar';archive(src);store=Store(tmp_path/'store')
    def finish():raise RuntimeError('export process failed')
    with pytest.raises(RuntimeError):store.import_stream(io.BytesIO(src.read_bytes()),'failed:1',finish=finish)
    assert not store.receipt_path('failed:1').exists()


@pytest.mark.parametrize('problem',['corrupt','unsafe'])
def test_bad_archive_cannot_be_registered(tmp_path,problem):
    src=tmp_path/'bad.tar';archive(src,**{problem:True});store=Store(tmp_path/'store')
    with pytest.raises(ValueError):store.import_archive(src,'bad:1')
    assert not (tmp_path/'escaped').exists() and not (store.root/'index.json').exists()


def test_static_setup_parsing_does_not_execute_source(tmp_path):
    target=tmp_path/'must-not-exist'
    source=f"from pathlib import Path\nPath({str(target)!r}).write_text('bad')\nfrom setuptools import setup\nsetup(name='example',version='1.2',install_requires=['numpy'])"
    assert python_metadata({'setup.py':source})['name']=='example'
    assert not target.exists()
    assert github_repository('https://github.com/org/repo/tree/main')=='org/repo'
    assert github_repository('https://github.com.evil.example/org/repo') is None


def test_python_version_selection_respects_upper_bound():
    assert python_series('>=3.12,<3.13')=='3.12'
    assert python_series('>=3.9,<3.11')=='3.10'
    with pytest.raises(ValueError):python_series('>=3.20')


def test_recipe_has_no_controller_files_or_unpinned_source():
    software={'source':{'package':'example','installer':'pypi','selected_version':'1.2'}}
    files=python_recipe(software,'example-base:fixed')
    assert set(files)=={'Dockerfile','requirements.txt','probe.py','native-tools.json'}
    assert json.loads(files['native-tools.json']) == []
    assert files['requirements.txt']=='example==1.2\n'
    assert 'ENTRYPOINT []' in files['Dockerfile']
    assert files['Dockerfile'].index('ENV PYTHONPATH="" PYTHONNOUSERSITE=1') < files['Dockerfile'].index('python -m pip check')
    assert 'python -m ensurepip --upgrade' in files['Dockerfile']
    with pytest.raises(ValueError):context_tar({'../secret':'no'})
    with pytest.raises(ValueError):python_recipe({'source':{'package':'example','installer':'python_github','source_repository':'org/repo','commit':'main'}},'base')


def test_failed_install_cannot_become_checked_or_exported(tmp_path,monkeypatch):
    import biopack.market.install as installer
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG',str(tmp_path/'absent-runtime.json'))
    monkeypatch.delenv('BIOPACK_WSL_DISTRO',raising=False)
    monkeypatch.setattr(installer.shutil,'disk_usage',lambda p:type('D',(),{'free':100*1024**3})())
    monkeypatch.setattr(installer,'inspect',lambda image:(_ for _ in ()).throw(RuntimeError('missing base')))
    software={'software_id':'example','methods':[],'source':{'resolution_file':'record.json','resolution_sha256':'0'*64}}
    first=install_one(tmp_path,software,'base')
    assert first['status']=='failed' and first['installation']=='not_run' and first['oci']=='not_run'
    assert install_one(tmp_path,software,'base')['attempt']==first['attempt']
    second=install_one(tmp_path,software,'base',retry=True)
    assert second['attempt']!=first['attempt']
    assert Path(first['attempt'],'attempt.json').is_file()


def test_github_fallback_pins_same_requested_ref(tmp_path,monkeypatch):
    import httpx
    import biopack.market.catalogue as catalogue
    from types import SimpleNamespace
    real_client=httpx.Client;seen=[];commit='a'*40
    def handler(request):
        seen.append(str(request.url))
        if request.url.host=='api.github.com':return httpx.Response(200,json={'sha':commit})
        if request.url.path.endswith('/pyproject.toml'):return httpx.Response(200,text='[project]\nname="example"\nversion="1.2"\n')
        return httpx.Response(404)
    monkeypatch.setattr(catalogue.httpx,'Client',lambda **kw:real_client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(catalogue.process,'run',lambda *a,**kw:SimpleNamespace(returncode=1,stdout='',stderr='network failure'))
    row={'method_id':'method','method_name':'Example','code_url':'https://github.com/org/repo',
         'latest_version':'v1.2','version_kind':'GitHub release','version_component':'example'}
    result=catalogue.resolve(row,tmp_path/'attempt')
    assert result['commit']==commit and result['selected_source_ref']=='v1.2'
    assert 'https://api.github.com/repos/org/repo/commits/v1.2' in seen
    assert result['status']=='source_recipe_pending'


def test_pypi_homonym_is_not_installable(tmp_path,monkeypatch):
    import httpx
    import biopack.market.catalogue as catalogue
    real_client=httpx.Client
    response={'info':{'name':'example','version':'1.2','project_urls':{'Source':'https://github.com/other/unrelated'}},'urls':[{'filename':'example.whl'}]}
    monkeypatch.setattr(catalogue.httpx,'Client',lambda **kw:real_client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json=response))))
    result=catalogue.resolve({'method_id':'method','method_name':'Example','code_url':'https://github.com/org/repo',
        'latest_version':'1.2','version_kind':'PyPI current','version_component':'example'},tmp_path/'attempt')
    assert result['status']=='needs_source_identity_review' and result['installation']=='not_run'


def test_shared_layer_selection_respects_linux_version_constraints():
    from biopack.market.families import select
    bases={'3.11':'compiler','families':[{'python':'3.11','image':'numerical','pins':{'numpy':'2.4.6'}}]}
    assert select({'requirements':['numpy>=2']},'3.11',bases)=='numerical'
    assert select({'requirements':['numpy<2']},'3.11',bases)=='compiler'
    assert select({'requirements':['numpy<2; sys_platform == "win32"','numpy>=2; sys_platform == "linux"']},'3.11',bases)=='numerical'
    assert select({'requirements':None},'3.11',bases)=='compiler'


def test_incompatible_python_does_not_abort_other_queue_items(tmp_path,monkeypatch):
    import biopack.market.install as installer
    rows=[{'software_id':'old','source':{'installer':'pypi','requires_python':'==3.7.*'}},
          {'software_id':'current','source':{'installer':'pypi','requires_python':'>=3.11'},'methods':[{'name':'Current'}]}]
    monkeypatch.setattr(installer,'plan',lambda root:{'software':rows})
    seen=[]
    def fake(root,software,base,retry=False):
        seen.append(software['software_id']);return {'attempt':'test-only','status':'failed'}
    monkeypatch.setattr(installer,'install_one',fake)
    installer.batch(tmp_path,{'3.11':'test-base'})
    assert seen==['current']
    record=json.loads(next((tmp_path/'queues').glob('*.json')).read_text())
    assert record['status']=='eligible_queue_finished' and record['deferred'][0]['software_id']=='old'


def test_software_reuse_requires_version_and_repository_match():
    from biopack.market.families import select
    bases={'3.11':'compiler','verified_software_bases':[{'package':'example','version':'1.2','source_repository':'org/repo','python':'3.11','image':'old-tested-image'}]}
    source={'package':'example','selected_version':'1.2','source_repository':'org/repo'}
    assert select(source,'3.11',bases)=='old-tested-image'
    assert select({**source,'selected_version':'1.3'},'3.11',bases)=='compiler'
    assert select({**source,'source_repository':'unrelated/repo'},'3.11',bases)=='compiler'


def test_torch_layer_requires_relevant_dependencies_and_respects_gpu_exclusion():
    from biopack.market.families import select
    bases={'3.11':'compiler','families':[{'python':'3.11','image':'torch-cpu',
        'pins':{'torch':'2.5.1+cpu','numpy':'1.26.4'},'requires_any':['torch'],
        'excludes':['flash-attn','cupy']}]}
    assert select({'requirements':['numpy']},'3.11',bases)=='compiler'
    assert select({'requirements':['torch>=2.0']},'3.11',bases)=='torch-cpu'
    assert select({'requirements':['torch>=2.6']},'3.11',bases)=='compiler'
    assert select({'requirements':['torch','flash_attn']},'3.11',bases)=='compiler'


def test_cpu_and_gpu_attempts_have_separate_identity(tmp_path,monkeypatch):
    import biopack.market.install as installer
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG',str(tmp_path/'none'))
    monkeypatch.delenv('BIOPACK_WSL_DISTRO',raising=False)
    monkeypatch.setattr(installer.shutil,'disk_usage',lambda p:type('D',(),{'free':100*1024**3})())
    monkeypatch.setattr(installer,'inspect',lambda image:(_ for _ in ()).throw(RuntimeError('test-only missing base')))
    software={'software_id':'example','methods':[],'source':{'resolution_file':'record.json','resolution_sha256':'0'*64}}
    cpu=installer.install_one(tmp_path,software,'base')
    gpu=installer.install_one(tmp_path,software,'base',variant='torch251-cu121',gpu=True)
    assert cpu['software_id']==gpu['software_id'] and cpu['environment_id']!=gpu['environment_id']
    assert cpu['attempt']!=gpu['attempt'] and gpu['gpu_execution']=='not_run'
    assert installer.install_one(tmp_path,software,'base',variant='torch251-cu121',gpu=True)['attempt']==gpu['attempt']
    with pytest.raises(ValueError):installer.install_one(tmp_path,software,'base',variant='../other',gpu=True)
    with pytest.raises(ValueError):installer.install_one(tmp_path,software,'base',gpu=True)


def test_gpu_discovery_includes_indirect_inventory_and_foundation_models(tmp_path):
    from biopack.market.gpu import candidates
    rows=[{'software_id':'direct','source':{'requirements':['torch>=2.0']},'methods':[]},
        {'software_id':'indirect','source':{},'methods':[]},
        {'software_id':'model','source':{},'methods':[{'category':'细胞基础模型'}]},
        {'software_id':'other','source':{'requirements':['numpy']},'methods':[]}]
    path=tmp_path/'installations/indirect/001';path.mkdir(parents=True)
    (path/'software-inventory.json').write_text(json.dumps({'packages':[{'name':'torch','version':'2.5.1'}]}))
    found=candidates(tmp_path,rows)
    assert {r['software_id'] for r in found}=={'direct','indirect','model'}
    assert found[1]['gpu_selection_evidence'][0]['kind']=='installed_dependency'


def test_gpu_failure_is_recorded_without_claiming_execution(tmp_path,monkeypatch):
    import biopack.market.install as installer
    from biopack.market.gpu import probe_image,verify_cuda_package
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG',str(tmp_path/'absent-config.json'))
    monkeypatch.setattr(installer,'run_command',lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('no CUDA device')))
    result=probe_image('test-image',tmp_path)
    assert result['status']=='failed' and result['scientific_analysis']=='not_run'
    assert (tmp_path/'gpu-result.json').is_file()
    with pytest.raises(RuntimeError):verify_cuda_package('test-cpu-image',tmp_path)


def test_gpu_runtime_modes_are_explicit_and_do_not_modify_host_config(tmp_path,monkeypatch):
    from biopack.market.gpu import runtime_flags
    config=tmp_path/'runtime.json';monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG',str(config))
    assert runtime_flags()==['--gpus','all']
    config.write_text(json.dumps({'docker_gpu_transport':'nvidia_runtime'}))
    assert runtime_flags()[:2]==['--runtime','nvidia']
    config.write_text(json.dumps({'docker_gpu_transport':'unrecognized'}))
    with pytest.raises(ValueError):runtime_flags()


def test_cuda_pin_cannot_be_satisfied_by_preinstalled_cpu_build():
    from biopack.market.gpu import cuda_requirements
    from packaging.requirements import Requirement
    pin=cuda_requirements({'torch':'2.2.2'})[0]
    assert pin=='torch==2.2.2+cu121'
    assert Requirement(pin).specifier.contains('2.2.2+cu121')
    assert not Requirement(pin).specifier.contains('2.2.2+cpu')
    with pytest.raises(ValueError):cuda_requirements({'torch':'2.2.2+cpu'})


def test_one_deferred_gpu_software_does_not_block_other_candidates(tmp_path,monkeypatch):
    import biopack.market.gpu as gpu
    import biopack.market.install as installer
    from biopack.market import families
    rows=[{'software_id':'waiting','source':{},'methods':[]},
          {'software_id':'ready','source':{},'methods':[{'name':'Ready'}]}]
    monkeypatch.setattr(gpu,'plan',lambda root:{'software_candidates':rows})
    monkeypatch.setattr(families,'select',lambda *a:'gpu-base')
    seen=[]
    def fake(root,item,base,**kwargs):
        seen.append(item['software_id']);return {'attempt':'test-only','status':'failed','gpu_execution':'not_run'}
    monkeypatch.setattr(installer,'install_one',fake)
    gpu.batch(tmp_path,{'variant_by_image':{'gpu-base':'cuda121'},'deferred_software':{'waiting':'separate compatibility repair'}})
    assert seen==['ready']
    record=json.loads(next((tmp_path/'queues').glob('*.json')).read_text())
    assert record['deferred'][0]['software_id']=='waiting' and record['status']=='eligible_queue_finished'


def test_poetry_constraints_and_optional_dependencies_are_not_lost():
    metadata=python_metadata({'pyproject.toml':'[tool.poetry]\nname="example"\nversion="0.5"\n[tool.poetry.dependencies]\npython=">=3.7.2,<3.11"\nnumpy="^1.21.5"\nllvmlite="^0.38.0"\nsphinx={version="<4",optional=true}\n'})
    assert python_series(metadata['requires_python'])=='3.10'
    assert metadata['requirements']==['numpy>=1.21.5,<2.0.0','llvmlite>=0.38.0,<0.39.0']
    assert all('sphinx' not in r for r in metadata['requirements'])


def test_conditional_poetry_dependencies_remain_explicit():
    metadata=python_metadata({'pyproject.toml':'[tool.poetry]\nname="example"\n[tool.poetry.dependencies]\npython="^3.9"\nlegacy={version="^1",python="<3.10"}\n'})
    assert metadata['requirements'] is None
    assert metadata['unresolved_dependency_declarations']['legacy']['python']=='<3.10'
    assert metadata['requires_python']=='>=3.9.0,<4.0.0'
    from biopack.market.catalogue import poetry_constraint
    assert poetry_constraint('^0')=='>=0.0.0,<1.0.0'
    assert poetry_constraint('^0.0')=='>=0.0.0,<0.1.0'


def test_conditional_metadata_keeps_gpu_candidate_without_claiming_base_compatibility(tmp_path):
    from biopack.market.gpu import candidates
    from biopack.market.families import select
    source={'requirements':None,'metadata_details':{'parsed_requirements':['scvi-tools>=0.16.4'],
        'unresolved_dependency_declarations':{'torch':{'version':'^2','python':'>=3.10'}}}}
    found=candidates(tmp_path,[{'software_id':'conditional','source':source,'methods':[]}])
    assert len(found)==1
    assert {r['kind'] for r in found[0]['gpu_selection_evidence']}=={'declared_dependency','unresolved_dependency'}
    assert select(source,'3.11',{'3.11':'','families':[{'python':'3.11','image':'gpu',
        'pins':{'scvi-tools':'1.0.0','torch':'2.5.1'}}]})==''


def test_multiline_requirement_separators_do_not_disable_shared_layer_selection():
    from biopack.market.families import select
    bases={'3.11':'fallback','families':[{'python':'3.11','image':'gpu','pins':{'torch':'2.5.1+cu121'}}]}
    assert select({'requirements':['','  ',' torch>=2.0 ']},'3.11',bases)=='gpu'
    assert select({'requirements':['torch>=2.0','invalid dependency !!!']},'3.11',bases)=='fallback'
    assert select({'requirements':['torch>=2.0',{'version':'2'}]},'3.11',bases)=='fallback'


def test_setup_requirements_file_is_read_statically_and_invalid_includes_are_unresolved():
    setup='''from setuptools import setup
with open("requirements.txt") as f:
    required=f.read().splitlines()
raise RuntimeError("Never execute source metadata")
setup(name="example", install_requires=required)
'''
    result=python_metadata({'setup.py':setup,'requirements.txt':'# comment\n\ntorch>=2 # detail\nnumpy==1.26.4\n'})
    assert result['requirements']==['torch>=2','numpy==1.26.4']
    assert python_metadata({'setup.py':setup,'requirements.txt':'-r other.txt\ntorch>=2'})['requirements'] is None
    assert python_metadata({'setup.py':setup.replace('"requirements.txt"','filename'),'requirements.txt':'torch'})['requirements'] is None
    conditional='if False:\n    with open("requirements.txt") as f:\n        required=f.read().splitlines()\nsetup(name="example",install_requires=required)'
    assert python_metadata({'setup.py':conditional,'requirements.txt':'torch'})['requirements'] is None


def test_image_inspection_retries_transport_only_without_submitting_work(monkeypatch):
    import subprocess
    from types import SimpleNamespace
    import biopack.market.install as installer
    calls=[]
    def run(args,**kwargs):
        calls.append(args)
        if len(calls)==1:raise subprocess.TimeoutExpired(args,45)
        return SimpleNamespace(returncode=0,stdout='[{"Id":"sha256:test"}]',stderr='')
    monkeypatch.setattr(installer.process,'run',run)
    monkeypatch.setattr(installer.time,'sleep',lambda delay:None)
    result=installer.inspect('image')
    assert calls==[['docker','image','inspect','image']]*2
    assert result['_biopack_read_attempts'][0]['status']=='transport_timeout'
    calls.clear()
    def absent(args,**kwargs):
        calls.append(args);return SimpleNamespace(returncode=1,stdout='',stderr='No such image')
    monkeypatch.setattr(installer.process,'run',absent)
    with pytest.raises(RuntimeError,match='No such image'):installer.inspect('absent')
    assert len(calls)==1


def test_registry_identity_uses_exact_repository_links_in_distribution_description():
    from biopack.market.catalogue import pypi_repositories,poetry_constraint
    info={'description':'Source: [code](https://github.com/Lab/Method). Not https://github.com/Lab/MethodPlus'}
    assert 'lab/method' in pypi_repositories(info)
    assert 'lab/method' not in pypi_repositories({'description':'https://github.com/Lab/MethodPlus'})
    assert poetry_constraint('=1.9.1')=='==1.9.1'


def test_repository_transfer_requires_observed_github_redirect(tmp_path):
    import httpx
    from biopack.market.catalogue import repository_transfer
    def response(request):
        if request.url.path=='/old/project':
            return httpx.Response(301,headers={'location':'https://github.com/new/project'})
        return httpx.Response(200,text='A source page')
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        canonical,evidence=repository_transfer(client,'old/project',{'new/project'},tmp_path)
        assert canonical=='new/project' and evidence['identity_verified']
        assert repository_transfer(client,'old/project',{'other/project'},tmp_path)[0] is None
        assert repository_transfer(client,'new/project',{'new/project'},tmp_path)[0] is None
    def external(request):
        if request.url.host=='github.com':return httpx.Response(302,headers={'location':'https://example.com/new/project'})
        return httpx.Response(200,text='Not GitHub')
    with httpx.Client(transport=httpx.MockTransport(external)) as client:
        assert repository_transfer(client,'old/project',{'new/project'},tmp_path)[0] is None


def test_conda_requires_exact_source_version_platform_and_native_probe():
    from biopack.market.conda import select_distribution,recipe
    d={'home':'https://github.com/lab/method','files':[
        {'version':'1.0','basename':'linux-64/method-1.0-h0_0.tar.bz2','labels':['main'],
         'attrs':{'subdir':'linux-64','build':'h0_0','build_number':0}},
        {'version':'2.0','basename':'linux-64/method-2.0-h0_1.tar.bz2','labels':['main'],
         'attrs':{'subdir':'linux-64','build':'h0_1','build_number':1}}]}
    selected=select_distribution(d,'lab/method','1.0')
    assert selected['version']=='1.0'
    with pytest.raises(ValueError,match='identity'):select_distribution(d,'other/method','1.0')
    with pytest.raises(ValueError,match='Exact'):select_distribution(d,'lab/method','3.0')
    src={'package':'method','selected_version':'1.0','conda_distribution':selected}
    with pytest.raises(ValueError,match='probe'):recipe({'source':src},'base')
    src['native_probes']=[{'argv':['method','--version']}]
    files=recipe({'source':src},'base')
    assert 'method=1.0=h0_0' in files['Dockerfile']
    assert 'Scientific' not in files['probe.py']


def test_source_subdirectory_is_safe_unique_and_keeps_original_metadata():
    from biopack.market.subdirectory import safe_subdirectory,metadata_paths,select_candidate
    from biopack.market.install import python_recipe
    for value in ['../bad','/bad','x/../bad','x//bad','x;echo bad','x\\bad']:
        with pytest.raises(ValueError):safe_subdirectory(value)
    paths=metadata_paths({'tree':[{'type':'blob','path':p} for p in ['Method/setup.py','tests/example/setup.py','docs/pyproject.toml']]})
    assert paths==['Method/setup.py']
    with pytest.raises(ValueError,match='Truncated'):metadata_paths({'truncated':True})
    candidates=[{'name':'Method','directory':'Method'}]
    assert select_candidate(candidates,'Method','lab/repo')['directory']=='Method'
    assert select_candidate(candidates*2,'Method','lab/repo') is None
    files=python_recipe({'source':{'installer':'python_github','package':'Method','source_repository':'lab/repo',
        'commit':'a'*40,'source_subdirectory':'Method'}},'base')
    assert '#subdirectory=Method' in files['requirements.txt']


def test_content_export_verifies_reused_blobs_and_never_invents_an_archive(tmp_path):
    source=tmp_path/'source.tar';descriptor=archive(source);data={}
    with tarfile.open(source) as tar:
        for member in tar:
            if member.name.startswith('blobs/sha256/'):
                data['sha256:'+member.name.split('/')[-1]]=tar.extractfile(member).read()
    calls=[]
    def fetch(identity,target):calls.append(identity);target.write_bytes(data[identity])
    store=Store(tmp_path/'store');first=store.import_descriptor(descriptor,'first',fetch)
    assert len(calls)==3 and first['archive_sha256'] is None and first['archive_bytes'] is None
    calls.clear();second=store.import_descriptor(descriptor,'second',fetch)
    assert calls==[] and second['transferred_blob_bytes']==0 and second['reused_blob_bytes_verified']>0
    exported=store.export_archive('first',tmp_path/'restored.tar')
    assert exported['image_tag']=='docker.io/biopack/market-export:first'
    with tarfile.open(tmp_path/'restored.tar') as tar:
        item=json.load(tar.extractfile('index.json'))['manifests'][0]
        assert item['annotations']['io.containerd.image.name']==exported['image_tag']
    restored=Store(tmp_path/'restored').import_archive(tmp_path/'restored.tar','restored')['descriptor']
    assert {k:restored[k] for k in descriptor}==descriptor
    layer=next(k for k,v in data.items() if v==b'example test-only layer')
    store.blob(layer).write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='corrupt'):store.import_descriptor(descriptor,'third',fetch)
    assert not store.receipt_path('third').exists()


def test_failed_content_fetch_does_not_publish_reference(tmp_path):
    source=tmp_path/'source.tar';descriptor=archive(source);store=Store(tmp_path/'store')
    def bad(identity,target):target.write_bytes(b'wrong')
    with pytest.raises(ValueError,match='checksum'):store.import_descriptor(descriptor,'bad',bad)
    assert not store.receipt_path('bad').exists()
    assert not list((store.root/'blobs/sha256').glob('*.tmp'))


def test_hub_source_selection_keeps_code_and_vocab_but_excludes_weights():
    from biopack.market.huggingface import software_files
    files,assets=software_files({'siblings':[{'rfilename':p} for p in ['setup.py','geneformer/tokenizer.py',
        'geneformer/token_dictionary.pkl','geneformer/weights.pt','model.safetensors','examples/train.py']]},'geneformer')
    assert files==['geneformer/token_dictionary.pkl','geneformer/tokenizer.py','setup.py']
    assert assets==['geneformer/weights.pt','model.safetensors']
    with pytest.raises(ValueError):software_files({'siblings':[{'rfilename':'../escape.py'}]},'geneformer')


def test_installation_claim_prevents_concurrent_duplicate_attempts(tmp_path,monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import biopack.market.install as installer
    entered=threading.Event();release=threading.Event();calls=[]
    def run(*args,**kwargs):
        calls.append(1);entered.set();assert release.wait(5);return {'status':'test_only'}
    monkeypatch.setattr(installer,'_install_one_locked',run)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(installer.install_one,tmp_path,{'software_id':'same'},'base')
        assert entered.wait(5)
        try:
            with pytest.raises(RuntimeError,match='already claimed'):installer.install_one(tmp_path,{'software_id':'same'},'base')
        finally:release.set()
        assert first.result()['status']=='test_only'
    assert calls==[1]


def test_parallel_queue_stops_without_submitting_remaining_jobs(tmp_path,monkeypatch):
    import biopack.market.install as installer
    calls=[]
    def run(root,item,base):
        calls.append(item['software_id']);(root/'STOP').write_text('stop')
        return {'attempt':'test-only','status':'test_only'}
    monkeypatch.setattr(installer,'install_one',run)
    jobs=[{'software_id':str(i),'source':{'installer':'pypi'},'methods':[{'name':str(i)}]} for i in range(6)]
    result=installer.batch_parallel(tmp_path,{'3.11':'base'},workers=1,software=jobs)
    assert calls==['0'] and result['status']=='stopped_after_current_attempt'


def test_git_archive_metadata_uses_pax_commit_without_extracting_code(tmp_path):
    from biopack.market.source_archive import metadata_from_archive
    source=tmp_path/'git.tar.gz';commit='b'*40
    with tarfile.open(source,'w:gz',pax_headers={'comment':commit}) as tar:
        raw=b'from setuptools import setup\nraise RuntimeError("never run")\nsetup(name="example")'
        item=tarfile.TarInfo('repo/setup.py');item.size=len(raw);tar.addfile(item,io.BytesIO(raw))
        link=tarfile.TarInfo('repo/DESCRIPTION');link.type=tarfile.SYMTYPE;link.linkname='/etc/passwd';tar.addfile(link)
    result=metadata_from_archive(source,commit)
    assert result['commit']==commit and list(result['files'])==['setup.py']
    with pytest.raises(ValueError,match='commit'):metadata_from_archive(source,'a'*40)


def test_documented_dependencies_require_evidence_and_reject_pip_options():
    from biopack.market.install import python_recipe,python_series
    source={'installer':'pypi','package':'example','selected_version':'1.0',
        'documented_requirements':['torch>=1.5','numpy<2']}
    with pytest.raises(ValueError,match='evidence'):python_recipe({'source':source},'base')
    source['documented_requirements_evidence']=[{'path':'frozen-readme','sha256':'a'*64}]
    files=python_recipe({'source':source},'base')
    assert files['requirements.txt']=='example==1.0\ntorch>=1.5\nnumpy<2\n'
    for unsafe in ['--extra-index-url https://example.invalid','numpy\n-r /private',
                   'example @ https://example.invalid/source.zip']:
        source['documented_requirements']=[unsafe]
        with pytest.raises(ValueError):python_recipe({'source':source},'base')
    assert python_series('>=3.6,<=3.8')=='3.7'
    assert python_series('>=3.6,<3.9')=='3.8'


def test_archive_download_streams_and_does_not_overwrite_evidence(tmp_path):
    import httpx
    from biopack.market.source_archive import download_file
    payload=b'archive-test-payload'
    client=httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,content=payload)))
    receipt=download_file(client,'https://example.test/source.tar.gz',tmp_path,'source.tar.gz')
    assert receipt['sha256']==hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValueError,match='replace'):download_file(client,'https://example.test/source.tar.gz',tmp_path,'source.tar.gz')
    assert (tmp_path/'source.tar.gz').read_bytes()==payload
    with pytest.raises(ValueError,match='filename'):download_file(client,'https://example.test/source',tmp_path,'../escape')


def test_git_cache_does_not_create_duplicate_software_but_extras_do():
    from biopack.market.install import software_identity
    source={'installer':'python_github','package':'example','source_repository':'owner/repo','commit':'a'*40}
    assert software_identity(source)==software_identity({**source,'source_archive_sha256':'b'*64})
    assert software_identity(source)!=software_identity({**source,'documented_requirements':['igraph']})
    assert software_identity(source)!=software_identity({**source,'commit':'c'*40})


def test_state_file_sharing_lock_is_retried_without_masking_corruption(tmp_path,monkeypatch):
    from biopack.market.oci import read_json,write_json
    import biopack.market.oci as oci
    monkeypatch.setattr(oci.time,'sleep',lambda n:None)
    target=tmp_path/'state.json';original=Path.replace;calls=[]
    def replacement(self,other):
        calls.append(1)
        if len(calls)==1:raise PermissionError('simulated transient sharing lock')
        return original(self,other)
    monkeypatch.setattr(Path,'replace',replacement)
    write_json(target,{'status':'complete'});assert len(calls)==2
    original_read=Path.read_text;reads=[]
    def reading(self,*args,**kwargs):
        reads.append(1)
        if len(reads)==1:raise PermissionError('simulated transient sharing lock')
        return original_read(self,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',reading)
    assert read_json(target)=={'status':'complete'} and len(reads)==2
    target.write_text('corrupt')
    with pytest.raises(json.JSONDecodeError):read_json(target)


def test_script_source_subset_preserves_bytes_and_rejects_weights(tmp_path):
    from biopack.market.script_recipe import code_archive
    archive=tmp_path/'upstream.tar.gz';raw=b'raise RuntimeError("must never execute on controller")\n'
    with tarfile.open(archive,'w:gz') as tar:
        item=tarfile.TarInfo('upstream/algorithm.py');item.size=len(raw);tar.addfile(item,io.BytesIO(raw))
        item=tarfile.TarInfo('upstream/link.py');item.type=tarfile.SYMTYPE;item.linkname='/etc/passwd';tar.addfile(item)
    result=code_archive(archive,['algorithm.py'],tmp_path/'code.tar.gz')
    assert result['files'][0]['sha256']==hashlib.sha256(raw).hexdigest()
    with tarfile.open(tmp_path/'code.tar.gz') as tar:assert tar.extractfile('algorithm.py').read()==raw
    with pytest.raises(ValueError,match='assets'):code_archive(archive,['weights.pt'],tmp_path/'bad.tar.gz')
    with pytest.raises(ValueError,match='regular'):code_archive(archive,['link.py'],tmp_path/'link.tar.gz')
    with pytest.raises(ValueError,match='missing'):code_archive(archive,['absent.py'],tmp_path/'missing.tar.gz')


def test_context_starts_with_dockerfile_not_host_pax_metadata(tmp_path):
    from biopack.market.install import write_context
    payload=tmp_path/'source.tar.gz';payload.write_bytes(b'unchanged source bytes')
    target=tmp_path/'context.tar'
    write_context({'source.tar.gz':payload,'Dockerfile':'FROM test-only\n'},target)
    assert target.read_bytes().startswith(b'Dockerfile\0')
    with tarfile.open(target) as tar:
        info=tar.getmember('source.tar.gz')
        assert not info.pax_headers and info.mtime==0 and info.uname==''
        assert tar.extractfile(info).read()==payload.read_bytes()


def test_gpu_queue_preserves_claim_failure_and_continues_independent_jobs(tmp_path,monkeypatch):
    import biopack.market.gpu as gpu
    import biopack.market.install as installer
    import biopack.market.families as families
    jobs=[{'software_id':str(i),'source':{},'methods':[{'name':str(i)}]} for i in range(2)]
    monkeypatch.setattr(gpu,'plan',lambda root:{'software_candidates':jobs})
    monkeypatch.setattr(families,'select',lambda *args:'gpu-test-only')
    calls=[]
    def run(root,item,base,**kwargs):
        calls.append(item['software_id'])
        if item['software_id']=='0':raise RuntimeError('Installation is already claimed: 0')
        return {'attempt':'test-only','status':'test_only','gpu_execution':'not_run'}
    monkeypatch.setattr(installer,'install_one',run)
    gpu.batch(tmp_path,{'variant_by_image':{'gpu-test-only':'test'}})
    record=json.loads(next((tmp_path/'queues').glob('gpu-*.json')).read_text())
    assert calls==['0','1'] and record['status']=='eligible_queue_finished'
    assert [x['status'] for x in record['completed_attempts']]==['coordinator_failed','test_only']
    assert 'already claimed' in record['completed_attempts'][0]['reason']


def test_conda_identity_requires_source_and_checks_exact_pages_owner_path():
    from biopack.market.conda import repository_identity,select_distribution
    assert repository_identity('https://cole-trapnell-lab.github.io/cufflinks/assets/file')=='cole-trapnell-lab/cufflinks'
    assert repository_identity('https://other.github.io/cufflinks')!='cole-trapnell-lab/cufflinks'
    assert repository_identity('https://cole-trapnell-lab.github.io.evil.test/cufflinks') is None
    assert repository_identity('https://cole-trapnell-lab.github.io/') is None
    with pytest.raises(ValueError,match='explicit verified'):select_distribution({},None,'1.0')
    with pytest.raises(ValueError,match='identity'):select_distribution({'home':'https://other.github.io/cufflinks'},'cole-trapnell-lab/cufflinks','1.0')


def test_explicit_legacy_bioconductor_release_downloads_exact_archive(tmp_path,monkeypatch):
    import httpx
    import biopack.market.r_sources as sources
    content=io.BytesIO()
    with tarfile.open(fileobj=content,mode='w:gz') as tar:
        data=b'Package: LegacyRNA\nVersion: 0.1\nTitle: Test only\nLicense: MIT\n'
        entry=tarfile.TarInfo('LegacyRNA/DESCRIPTION');entry.size=len(data);tar.addfile(entry,io.BytesIO(data))
    urls=[];original=httpx.Client
    def respond(request):
        urls.append(str(request.url));return httpx.Response(200,content=content.getvalue())
    monkeypatch.setattr(sources.httpx,'Client',lambda **kwargs:original(transport=httpx.MockTransport(respond)))
    row={'catalogue_record':{},'package':'LegacyRNA','selected_version':'0.1','installer':'bioconductor','status':'pending','evidence':[],'reason':'Prior source unavailable'}
    result=sources.resolve_r(row,tmp_path/'legacy',{'release_version':'3.11','r_ver_for_bioc_ver':{'3.11':'4.0'}})
    assert result['status']=='ready' and result['r_series']=='4.0'
    assert result.get('reason') is None and result['previous_source_issue']=='Prior source unavailable'
    assert urls==['https://bioconductor.org/packages/3.11/bioc/src/contrib/LegacyRNA_0.1.tar.gz']


def test_source_script_subdirectory_rejects_escape_and_unreviewed_path(tmp_path):
    from biopack.market.script_recipe import recipe
    code=tmp_path/'code.tar.gz';code.write_bytes(b'test-only')
    source={'installer':'python_script','package':'test-only','commit':'a'*40,'code_archive':str(code),
        'code_archive_sha256':hashlib.sha256(code.read_bytes()).hexdigest(),'requirements':['numpy'],
        'script_evidence':{'path':'review.json'},'code_manifest':{'files':[{'path':'src/models.py'}]},
        'script_layout':{'working_directory':'src','modules':['models'],'entrypoints':['python main.py']}}
    assert 'WORKDIR /opt/biopack-method/src\n' in recipe({'source':source},'test-only')['Dockerfile']
    for path in ['../outside','/tmp','unknown','src\nRUN command']:
        source['script_layout']['working_directory']=path
        with pytest.raises(ValueError):recipe({'source':source},'test-only')


def test_native_package_probe_rejects_broken_command_even_with_importable_root(monkeypatch):
    import importlib,importlib.metadata,sys
    from pathlib import Path
    from types import SimpleNamespace
    from biopack.market.install import PROBE
    class BrokenCommand:
        name='example';value='omitted_subpackage:main';group='console_scripts'
        def load(self):raise ModuleNotFoundError('missing packaged CLI submodule')
    dist=SimpleNamespace(version='1.0',entry_points=[BrokenCommand()],files=[],metadata={'Name':'test-only'},
        read_text=lambda name:'test_only_root')
    monkeypatch.setattr(importlib.metadata,'distribution',lambda name:dist)
    monkeypatch.setattr(importlib,'import_module',lambda name:SimpleNamespace())
    monkeypatch.setattr(sys,'argv',['probe.py','test-only','1.0'])
    monkeypatch.setattr(Path,'read_text',lambda *a,**k:'[]')
    with pytest.raises(ModuleNotFoundError,match='CLI submodule'):exec(PROBE,{})


def test_pinned_source_download_accepts_github_case_but_not_unpinned_revision(tmp_path,monkeypatch):
    from biopack.market import source_archive
    calls=[]
    def download(repo,ref,folder):
        calls.append((repo,ref));return tmp_path/'source.tar.gz',{'sha256':'test-only'}
    monkeypatch.setattr(source_archive,'download_github_archive',download)
    source={'installer':'r_github','source_repository':'Owner/Rpackage','commit':'a'*40}
    source_archive.prepare(source,tmp_path)
    assert calls==[('owner/rpackage','a'*40)]
    source['commit']='main'
    with pytest.raises(ValueError,match='verified repository and commit'):source_archive.prepare(source,tmp_path)
