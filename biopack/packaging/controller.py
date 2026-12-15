from biopack.packaging.feedback import input_descriptors
import copy
from contextlib import ExitStack
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
from biopack import process as subprocess
import time
import uuid
import yaml
from biopack.common import ROOT,BioPackError,read_json,write_json,sha256,require,contract,resolve
from biopack.execution import run
from biopack.packaging.model import Model
from biopack.packaging.sources import resolve_sources
from biopack.packaging.planner import discover,environment_plan,select_evidence
from biopack.packaging.generator import generate,make_context,prepare_assets
from biopack.packaging.diagnostics import write_diagnostics
from biopack.interfaces.registry import interface_scope, active_config
from biopack.packaging.resources import check_build_storage
from biopack.packaging.evidence import build_index
from biopack.packaging.contracts import preflight, verify_plan, verify_preflight

def record_contract_plans(folder,classification,source_report,state=None):
    build_index(source_report,folder,classification,state)
    write_json(Path(folder)/'contract-plans.json',{'version':'1.0.0','capabilities':[
        {'capability_id':c['capability_id'],'contract_id':c.get('contract_id'),
         'assessment':c.get('contract_assessment',{'status':'not_run','reason':'Historical classification; structured mapping absent'}),
         'plan':c.get('execution_plan'), 'execution':(state or {}).get('capabilities',{}).get(c['capability_id'],{})} for c in classification['capabilities']],
         'policy':'Mapping is a grounded model interpretation. Input content, execution, fidelity and runtimes remain independent gates.'})

def frozen_hash():
    paths=[ROOT/'biopack/validation.py']+sorted((ROOT/'task_specs').rglob('*.json'))+sorted((ROOT/'data_types').glob('*.json'))
    paths+=sorted((ROOT/'extensions').rglob('*.json'))+sorted((ROOT/'taxonomy').glob('*.json'))
    paths+=sorted((ROOT/'interfaces').glob('*.yaml'))
    paths+=sorted((ROOT/'agent').glob('*.json'))
    return hashlib.sha256(''.join(sha256(p) for p in paths).encode()).hexdigest()

def agent_hash():
    # In a wheel the executing package and the packaged build context are
    # separate trees. Hash both and exclude nested resources only by relative path.
    package=Path(__file__).resolve().parents[1]
    roots=[('biopack',package)]
    context=(ROOT/'biopack').resolve()
    if context!=package:
        roots.append(('context/biopack',context))
    h=hashlib.sha256()
    for prefix,root in roots:
        paths=sorted(p for p in root.rglob('*.py') if '_resources' not in p.relative_to(root).parts)
        require(paths,'E_FROZEN','No controller source files found in '+prefix)
        for path in paths:
            h.update((prefix+'/'+path.relative_to(root).as_posix()+sha256(path)).encode())
    return h.hexdigest()


def effective_target(source_manifest,config,report):
    target=copy.deepcopy(source_manifest.get('target',{'os':'linux','architecture':'amd64','device':'cpu','offline':True}))
    explicit=[v for v in (target.get('python_environment'),config.get('python_environment')) if v is not None]
    require(all(v in ('inherited','isolated') for v in explicit),'E_TARGET','Unknown Python environment policy')
    require(len(set(explicit))<=1,'E_TARGET','Manifest and configuration Python environment policies conflict')
    if explicit:target['python_environment']=explicit[0]
    elif any(s.get('knowledge_match') for s in report['sources']):target['python_environment']='isolated'
    return target

def classify_only(manifest,output,goal=None,config_file=None):
    cfg=yaml.safe_load(Path(config_file).read_text(encoding='utf-8')) if config_file else {}
    with interface_scope((cfg or {}).get('interfaces',{'version':'1.0.0','mode':'auto','contracts':[]})):
        return _classify_only(manifest,output,goal,config_file)

def _classify_only(manifest,output,goal=None,config_file=None):
    folder=Path(output).resolve(); require(not folder.exists() or not any(folder.iterdir()),'E_OUTPUT_EXISTS','Classification output must be new'); folder.mkdir(parents=True,exist_ok=True)
    cfg=yaml.safe_load(Path(config_file).read_text(encoding='utf-8')) if config_file else {}
    report,source_manifest=resolve_sources(manifest,folder/'sources',cfg)
    goal=goal or source_manifest.get('goal') or 'Discover complete executable single-cell, bulk and spatial RNA/ATAC analysis capabilities, distinguish all input modes and report unmatched or out-of-scope functions.'
    model=Model((cfg or {}).get('model',{'provider':'codex','max_calls':None,'timeout_seconds':420}),folder/'model')
    report=select_evidence(model,report,goal); write_json(folder/'selected-sources.json',report)
    target=effective_target(source_manifest,cfg or {},report)
    result=discover(model,report,goal,target,**({'knowledge_root':cfg['knowledge_index_root']} if (cfg or {}).get('knowledge_index_root') else {}))
    record_contract_plans(folder,result,report)
    result.update(source_resolution=[{'source_id':s['source_id'],'status':s['status'],'error':s.get('error')} for s in report['sources']],model_usage=model.usage)
    write_diagnostics(folder,result,report)
    write_json(folder/'classification.json',result)
    from biopack.method_docs import write_manual
    write_manual(folder,result,report,goal)
    return result

def event(folder,stage,**data):
    item={'time':time.time(),'stage':stage,**data}
    with (folder/'events.jsonl').open('a',encoding='utf-8') as log: log.write(json.dumps(item,ensure_ascii=False)+'\n')

def process(command,log,timeout,*,cwd=None):
    start=time.monotonic()
    with ExitStack() as stack:
        stream=stack.enter_context(Path(log).open('w',encoding='utf-8'))
        # Runtime warnings must not corrupt machine-readable version receipts.
        error=stack.enter_context(Path(str(log)+'.stderr.log').open('w',encoding='utf-8')) if Path(log).suffix=='.json' else subprocess.STDOUT
        p=subprocess.Popen(command,stdout=stream,stderr=error,**({"cwd":cwd} if cwd else {}))
        try: code=p.wait(timeout=timeout)
        except (subprocess.TimeoutExpired,KeyboardInterrupt) as exc:
            p.kill(); p.wait(); raise BioPackError('E_TIMEOUT' if isinstance(exc,subprocess.TimeoutExpired) else 'E_CANCELLED',str(exc))
    return {'returncode':code,'elapsed_seconds':time.monotonic()-start,'log':str(log)}

def export_docker_archive(image_id,folder,timeout=900):
    """Stream binary output to a controller-owned file, then validate the archive.

    A runtime transport can return zero without creating its requested path.
    Keep incomplete exports and diagnostics, but never publish them as images.
    """
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    archive=folder/'image.docker.tar';partial=folder/('export-'+uuid.uuid4().hex[:8]+'.partial')
    log=folder/'export.log';start=time.monotonic()
    with partial.open('wb') as stream,log.open('wb') as errors:
        p=subprocess.Popen(['docker','save',image_id],stdout=stream,stderr=errors)
        try:code=p.wait(timeout=timeout)
        except (subprocess.TimeoutExpired,KeyboardInterrupt) as exc:
            p.kill();p.wait()
            raise BioPackError('E_TIMEOUT' if isinstance(exc,subprocess.TimeoutExpired) else 'E_CANCELLED',str(exc))
    diagnostic=log.read_bytes().decode('utf-8',errors='replace').lower()
    host_failure=any(s in diagnostic for s in ('read-only file system','input/output error','no space left on device','cannot connect to the docker daemon'))
    require(not host_failure,'E_RUNTIME_HOST','Container host prevented image export; inspect '+str(log))
    require(code==0 and partial.stat().st_size>0,'E_EXPORT','Docker did not produce a nonempty archive; inspect '+str(log))
    try:
        with tarfile.open(partial,'r:') as tar:
            members=tar.getmembers();names={m.name for m in members}
            require('manifest.json' in names or 'index.json' in names,'E_EXPORT','Archive lacks an image manifest')
            require(all(m.offset_data+m.size<=partial.stat().st_size for m in members),'E_EXPORT','Image archive is truncated')
    except (tarfile.TarError,OSError) as exc:raise BioPackError('E_EXPORT','Invalid Docker archive: '+str(exc)) from exc
    require(not archive.exists(),'E_OUTPUT_EXISTS','Refusing to replace an existing Docker archive')
    partial.rename(archive)
    receipt={'status':'passed','path':archive.name,'sha256':sha256(archive),'size_bytes':archive.stat().st_size,
             'elapsed_seconds':time.monotonic()-start,'transport':'binary_stdout','image_id':image_id}
    write_json(folder/'export.json',receipt);return receipt

def convert_sif(image_id,folder,config):
    folder=Path(folder); archive=folder/'image.docker.tar'
    if archive.is_file() and (folder/'export.json').is_file():
        exported=read_json(folder/'export.json')
        require(exported['image_id']==image_id and sha256(archive)==exported['sha256'],'E_CHECKSUM','Existing export differs from the validated image receipt')
    else:exported=export_docker_archive(image_id,folder,config.get('build_timeout_seconds',900))
    record={'docker_archive':exported,'sif':{'status':'not_run'}}
    saved=folder/'image-artifacts.json'
    if saved.is_file():
        prior=read_json(saved)
        if prior.get('sif',{}).get('status')=='passed':
            require(prior['docker_archive']['sha256']==exported['sha256'] and sha256(folder/'image.sif')==prior['sif']['sha256'],'E_CHECKSUM','Existing SIF changed')
            return prior
    if config.get('image_format')=='docker':
        write_json(saved,record)
        return record
    converter=subprocess.runtime_available('apptainer') or subprocess.runtime_available('singularity')
    sif=folder/'image.sif'
    if sif.exists():sif.rename(folder/('incomplete-'+uuid.uuid4().hex[:8]+'.sif'))
    if converter:
        command=[converter,'build',str(sif),'docker-archive://'+str(archive)]
        runtime=subprocess.check_output([converter,'--version'],text=True).strip()
    elif config.get('sif_builder_image'):
        # Offline native-SIF conversion inside an unprivileged helper container.
        builder=config['sif_builder_image']; runtime=builder
        tmpfs_mb=config.get('sif_tmpfs_mb',4096)
        require(isinstance(tmpfs_mb,int) and 512<=tmpfs_mb<=32768,'E_RESOURCE','SIF conversion tmpfs must be 512..32768 MiB')
        command=['docker','run','--rm','--network','none','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--mount',f'type=bind,source={folder.resolve()},target=/artifacts','--tmpfs',f'/tmp:rw,exec,size={tmpfs_mb}m','-e','APPTAINER_TMPDIR=/tmp','-e','APPTAINER_CACHEDIR=/tmp/cache','-e','HOME=/tmp',builder,'build','--disable-cache','/artifacts/image.sif','docker-archive:///artifacts/image.docker.tar']
        if os.environ.get('BIOPACK_CONSOLE_JOB_ID'):
            command[2:2] = ['--label', 'biopack.console.job=' + os.environ['BIOPACK_CONSOLE_JOB_ID']]
    else:
        record['sif']={'status':'blocked','reason':'No native converter or configured containerized converter','next_command':'apptainer build image.sif docker-archive://image.docker.tar'}; return record
    result=process(command,folder/'sif.log',config.get('build_timeout_seconds',900))
    record['sif']={'status':'passed' if result['returncode']==0 and sif.is_file() else 'failed','path':sif.name,'sha256':sha256(sif) if sif.is_file() else None,'converter':runtime,'elapsed_seconds':result['elapsed_seconds'],'temporary_filesystem_mb':config.get('sif_tmpfs_mb',4096) if not converter else None,'execution':{'apptainer':'not_run','singularity':'not_run'}}
    write_json(saved,record)
    return record

def test_requests(spec,manifest,manifest_path,fixture_folder=None):
    provided=manifest.get('validation_requests',{}).get(spec['contract_id'],[])
    if provided: return [resolve(Path(manifest_path).parent,p) for p in provided]
    if spec.get('interface_definition') and fixture_folder:
        from biopack.interfaces.fixtures import create_requests
        return create_requests(spec,fixture_folder)
    return [ROOT/e['path'] for e in spec.get('examples',[]) if e.get('expected')=='passed' and e.get('kind')!='executable_content_example']

def package(manifest,output,goal=None,config_file=None,resume=False):
    cfg=yaml.safe_load(Path(config_file).read_text(encoding='utf-8')) if config_file else {}
    config=(cfg or {}).get('interfaces',{'version':'1.0.0','mode':'auto','contracts':[]})
    if resume and (Path(output)/'interface-configuration.json').is_file():
        saved=read_json(Path(output)/'state.json')
        require(saved.get('interface_configuration_sha256')==sha256(Path(output)/'interface-configuration.json'),'E_FROZEN','Resolved interface configuration changed after freeze')
        config=read_json(Path(output)/'interface-configuration.json')
    destination=Path(output)
    require(not destination.exists() or resume or not any(destination.iterdir()),'E_OUTPUT_EXISTS','Agent output must be new, or use --resume')
    from .image_build import output_format
    direct=output_format(cfg or {})=='sif'
    runtime=None
    try:
        with subprocess.runtime_session(docker_image=None if direct else (cfg or {}).get('base_image','biopack/core:0.1.0')) as runtime, interface_scope(config):
            return _package(manifest,output,goal,config_file,resume)
    finally:
        if runtime and (destination/'state.json').is_file():
            write_json(destination/'runtime-sessions'/f'{uuid.uuid4().hex}.json',runtime)

def _package(manifest,output,goal=None,config_file=None,resume=False):
    manifest=Path(manifest).resolve(); folder=Path(output).resolve()
    require(not folder.exists() or resume or not any(folder.iterdir()),'E_OUTPUT_EXISTS','Agent output must be new, or use --resume')
    folder.mkdir(parents=True,exist_ok=True)
    cfg=yaml.safe_load(Path(config_file).read_text(encoding='utf-8')) if config_file else {}
    cfg=cfg or {}; model_config=cfg.get('model',{'provider':'codex','max_calls':None,'timeout_seconds':360})
    from . import image_build as images
    mode=images.output_format(cfg)
    direct=mode=='sif'
    runtime=images.native_runtime() if direct else 'docker'
    if direct:
        require(not cfg.get('native_python_executable'),'E_PARAMETER','Docker-bound interpreters cannot be used for native SIF builds')
        cfg={**cfg,'environment_reuse':'off','shared_images':'off'}
    state_path=folder/'state.json'
    state=read_json(state_path) if resume and state_path.exists() else {'version':'0.2.0','status':'running','manifest_sha256':sha256(manifest),'frozen_contracts_sha256':frozen_hash(),'capabilities':{},'human_interventions':[]}
    require(state['manifest_sha256']==sha256(manifest) and state['frozen_contracts_sha256']==frozen_hash(),'E_RESUME','Sources manifest or frozen validators changed; start a new job')
    config_hash=hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()
    require(state.get('agent_sha256',agent_hash())==agent_hash() and state.get('config_sha256',config_hash)==config_hash,'E_RESUME','Agent or configuration changed; start a new job')
    state.update(agent_sha256=agent_hash(),config_sha256=config_hash,image_format=mode)
    write_json(state_path,state); event(folder,'start',resume=resume)
    try:
        cached_classification=None
        if cfg.get('restart_from') and not resume:
            from biopack.packaging.restart import reuse_evidence
            source_report,cached_classification=reuse_evidence(cfg['restart_from'],manifest,folder,state['frozen_contracts_sha256'])
            source_manifest=yaml.safe_load(manifest.read_text(encoding='utf8'))
            state['human_interventions'].append({'kind':'explicit_development_restart','parent':str(Path(cfg['restart_from']).resolve()),'evidence':'source-evidence-reuse.json'})
        elif (folder/'sources/sources.json').exists() and resume:
            source_report=read_json(folder/'sources/sources.json'); source_manifest=yaml.safe_load(manifest.read_text(encoding='utf-8'))
        else: source_report,source_manifest=resolve_sources(manifest,folder/'sources',cfg)
        goal=goal or source_manifest.get('goal') or 'Identify callable complete analysis capabilities in scRNA/snRNA, scATAC, paired/unpaired/partially paired RNA+ATAC, bulk RNA, bulk ATAC and spatial RNA/ATAC. Do not infer a modality from file extension; report absent prerequisites and unsupported contracts.'
        target=effective_target(source_manifest,cfg,source_report)
        require(target.get('os','linux')=='linux' and target.get('architecture','amd64')=='amd64','E_TARGET','Current builder validates Linux amd64 only')
        if resume: require(state.get('goal',goal)==goal and state.get('target',target)==target,'E_RESUME','Goal/target changed')
        state.update(goal=goal,target=target); write_json(state_path,state)
        from biopack.packaging.native_python import probe as native_probe,public_context,bind as native_bind
        from biopack.packaging.execution_context import measured_base
        base_inventory=None
        native_inventory=None
        if cfg.get('native_python_executable'):
            require(cfg.get('shared_images','compatible')=='off' and cfg.get('environment_reuse','compatible')=='off',
                    'E_ENVIRONMENT','An explicit native interpreter requires shared_images: off and environment_reuse: off; its base is pinned separately')
            native_inventory=native_probe(cfg.get('base_image'),cfg['native_python_executable'])
            write_json(folder/'native-python-inventory.json',native_inventory)
        model=Model(model_config,folder/'model')
        if cached_classification is not None:
            from biopack.packaging.planner import validate_discovery
            classification=validate_discovery(cached_classification,source_report,target)
            write_json(folder/'classification.json',classification)
        elif resume and (folder/'classification.json').exists(): classification=read_json(folder/'classification.json')
        else:
            source_report=select_evidence(model,source_report,goal); write_json(folder/'selected-sources.json',source_report)
            discovery_target={**target}
            discovery_target['packaging_context']=public_context(goal,target,native_inventory,base_inventory)
            classification=discover(model,source_report,goal,discovery_target,**({'knowledge_root':cfg['knowledge_index_root']} if cfg.get('knowledge_index_root') else {})); write_json(folder/'classification.json',classification)
        for cap in classification['capabilities']:
            cap['python_environment']=target.get('python_environment','inherited')
            cap['packaging_context']=public_context(goal,target,native_inventory,base_inventory)
            if native_inventory and cap['status']=='matched':cap['native_python_binding']=native_bind(cap,native_inventory)
        write_json(folder/'classification.json',classification)
        record_contract_plans(folder,classification,source_report)
        write_json(folder/'interface-configuration.json',active_config())
        state['interface_configuration_sha256']=sha256(folder/'interface-configuration.json')
        plan=environment_plan(classification['capabilities'],cfg.get('shared_images','compatible'),**({'cross_source':True} if cfg.get('benchmark_cross_source') else {})); write_json(folder/'environment-plan.json',plan)
        write_diagnostics(folder,classification,source_report)
        if not any(c['status']=='matched' for c in classification['capabilities']):
            state['capabilities']={c['capability_id']:{'classification':c['status'],'status':'blocked','reason':c['rationale'],'attempts':[],'fidelity':'not_run','automatic_generation':True} for c in classification['capabilities']}
            state.update(status='blocked',delivery_status='blocked',model_usage=model.usage,success_scope='Source and capability assessment completed; no compatible executable capability, no build attempted',diagnostics='diagnostics.json')
            return state
        from biopack.packaging import environments
        reuse_policy=cfg.get('environment_reuse','compatible')
        require(reuse_policy in ('compatible','off'),'E_PARAMETER','environment_reuse must be compatible or off')
        write_json(folder/'environment-index.json',{'status':'not_run'} if direct else environments.index_registered())
        require(cfg.get('shared_images','compatible') in ('compatible','off'),'E_PARAMETER','shared_images must be compatible or off')
        handled=set()
        if cfg.get('shared_images','compatible')=='compatible':
            from biopack.packaging.shared import candidates,build_group
            for group_id,members in candidates(classification['capabilities'],**({'cross_source':True} if cfg.get('benchmark_cross_source') else {})):
                if resume and any(state['capabilities'].get(c['capability_id'],{}).get('status')=='passed' for c in members):
                    continue  # Preserve completed immutable deliveries on resume.
                try:
                    build_group(group_id,members,model,source_report,source_manifest,manifest,folder,state,cfg,target)
                    handled.update(c['capability_id'] for c in members)
                except Exception as exc:
                    code=getattr(exc,'code','E_AGENT')
                    state.setdefault('shared_image_attempts',[]).append({'group_id':group_id,'status':'split' if code=='E_SHARED_CONFLICT' else 'failed','code':code,'message':str(exc)})
                    if code=='E_SHARED_CONFLICT':
                        if cfg.get('benchmark_cross_source'):
                            previous=folder/'shared-images'/group_id/('isolated-fallback-'+uuid.uuid4().hex+'.json')
                            write_json(previous,{'reason':str(exc),'previous_capabilities':{c['capability_id']:state['capabilities'].get(c['capability_id']) for c in members}})
                            state.setdefault('isolated_fallbacks',[]).append({'group_id':group_id,'evidence':previous.relative_to(folder).as_posix(),'sha256':sha256(previous)})
                        event(folder,'shared_environment_split',group_id=group_id,reason=str(exc))
                    else:
                        for c in members:
                            key=c['capability_id'];handled.add(key)
                            state['capabilities'].setdefault(key,{'attempts':[],'classification':c['status'],'fidelity':'not_run'})
                            state['capabilities'][key].update(status='blocked' if code in ('E_RUNTIME_HOST','E_MODEL_BUDGET','E_ASSET') else 'failed',error={'code':code,'message':str(exc)})
                        if code=='E_RUNTIME_HOST':state['runtime_blocked']=str(exc)
                write_json(state_path,state)
        for cap in classification['capabilities']:
            key=cap['capability_id']; prior=state['capabilities'].get(key,{})
            if key in handled:continue
            if resume and prior.get('status')=='passed': continue
            item={'classification':cap['status'],'status':'not_run','attempts':[],'fidelity':'not_run','automatic_generation':True}
            state['capabilities'][key]=item; write_json(state_path,state)
            if state.get('runtime_blocked'):
                item.update(status='blocked',reason=state['runtime_blocked'],automatic_generation=False);write_json(state_path,state);continue
            if cap['status']!='matched': item.update(status='blocked',reason=cap['rationale']); write_json(state_path,state); continue
            method_dir=folder/'methods'/key; method_dir.mkdir(parents=True,exist_ok=True)
            try:
                from biopack.packaging.dependencies import python_compatible
                require(python_compatible(cap['environment']['python']),'E_ENVIRONMENT','Requested Python environment requires a configured compatible base; current generated image base is Python 3.11.18')
                spec=contract(cap['contract_id']); requests=test_requests(spec,source_manifest,manifest,method_dir/'validation-inputs')
                require(requests,'E_VALIDATION_DATA','No valid small-data requests available; supply explicit standard inputs')
                write_json(method_dir/'interface.json',spec)
                input_receipt=None
                if cap.get('execution_plan'):
                    verify_plan(cap['execution_plan'],source_report)
                    write_json(method_dir/'execution-plan.json',cap['execution_plan'])
                    input_receipt=preflight(cap['execution_plan'],requests,method_dir/'input-preflight.json')
                    item['contract_plan']={'status':'passed','plan_sha256':cap['execution_plan']['plan_sha256']}
                    item['input_preflight']={'status':input_receipt['status'],'report':(method_dir/'input-preflight.json').relative_to(folder).as_posix()}
                    verify_preflight(input_receipt)
                reuse=environments.reuse_capability(cap,source_report,target,state['frozen_contracts_sha256'],requests,method_dir,reuse_policy!='off' and mode=='both',require_recipes='image_format' in cfg)
                if reuse['status']=='reused_capability':
                    if input_receipt:verify_preflight(input_receipt)
                    old=read_json(reuse['bundle'])
                    item.update(status='passed',automatic_generation=False,reused_bundle=reuse['bundle'],reuse=reuse,
                        delivery_status='passed' if old.get('artifacts',{}).get('sif',{}).get('status')=='passed' else 'blocked')
                    cap['standard_tool_id']=reuse['tool_id']
                    event(folder,'reused_capability',capability=key,image_id=reuse['image_id'],bundle=reuse['bundle'])
                    write_json(state_path,state);continue
                prepare_assets(cap,method_dir/'assets')
                if not direct:
                    base_inventory=measured_base(cfg.get('base_image','biopack/core:0.1.0'))
                    write_json(method_dir/'base-environment-inventory.json',base_inventory)
                cap['packaging_context']=public_context(goal,target,native_inventory,base_inventory)
                interface_sha=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
                feedback=None; generated=None
                for attempt in range(cfg.get('max_repairs',2)+1):
                    if input_receipt:
                        verify_plan(cap['execution_plan'],source_report);verify_preflight(input_receipt)
                    check_build_storage(folder,cfg)
                    require(frozen_hash()==state['frozen_contracts_sha256'],'E_FROZEN','Frozen contracts modified')
                    require(agent_hash()==state['agent_sha256'],'E_FROZEN','Agent code changed during a running job')
                    require(hashlib.sha256(json.dumps(contract(cap['contract_id']),sort_keys=True).encode()).hexdigest()==interface_sha,'E_FROZEN','Resolved interface changed during generation')
                    attempt_folder=method_dir/f'attempt-{uuid.uuid4().hex[:8]}'; attempt_folder.mkdir()
                    prior_generation=generated
                    if feedback: write_json(attempt_folder/'repair-feedback.json',feedback)
                    try: generated=generate(model,cap,source_report,feedback,generated)
                    except BioPackError as exc:
                        item['attempts'].append({'attempt':attempt,'stage':'generation_validation','status':'failed','error':{'code':exc.code,'message':str(exc)}})
                        if exc.code in ('E_MODEL_UNAVAILABLE','E_MODEL_BUDGET'): raise
                        feedback={'stage':'generation_validation','error':{'code':exc.code,'message':str(exc)}}
                        responses=sorted((folder/'model').glob('*/response.json'))
                        if responses:
                            try: generated=read_json(responses[-1])
                            except ValueError: pass
                        write_json(state_path,state); continue
                    if prior_generation is not None:
                        patch=''.join(difflib.unified_diff(json.dumps(prior_generation,indent=2,sort_keys=True).splitlines(True),json.dumps(generated,indent=2,sort_keys=True).splitlines(True),fromfile='previous-generation.json',tofile='generation.json'))
                        (attempt_folder/'repair.patch').write_text(patch,encoding='utf-8')
                    base_reuse=environments.select_base(cap,generated,target,source_report,attempt_folder/'environment-reuse.json',reuse_policy!='off')
                    base=base_reuse.get('image_id') if base_reuse['status']=='reuse_environment' else cfg.get('base_image','biopack/core:0.1.0')
                    if direct:
                        base_tag=cfg.get('sif_base_image','python:3.11-slim')
                        base_info={'Id':None}
                    else:
                        base_info=json.loads(subprocess.check_output(['docker','image','inspect',base],text=True))[0]
                        base_tag='biopack/frozen-base:'+base_info['Id'].split(':')[-1][:16]
                        subprocess.run(['docker','tag',base_info['Id'],base_tag],check=True)
                    context=attempt_folder/'context'
                    if direct:tool=make_context(context,cap,generated,source_report,base_tag,target,sif=True)
                    elif base_reuse['status']=='reuse_environment':tool=make_context(context,cap,generated,source_report,base_tag,target,environment_reuse=base_reuse)
                    else:tool=make_context(context,cap,generated,source_report,base_tag,target)
                    tag=f'biopack/generated-{key}:{uuid.uuid4().hex[:12]}'
                    build=images.build_sif(runtime,attempt_folder,cfg.get('build_timeout_seconds',1800)) if direct else process(['docker','build','--network','default','-t',tag,str(context)],attempt_folder/'build.log',cfg.get('build_timeout_seconds',900))
                    result={'attempt':attempt,'context':context.relative_to(folder).as_posix(),'base_image_id':base_info['Id'],'environment_reuse':base_reuse['status'],'build':build,'tests':[],'generated_sha256':sha256(context/'generated_adapter.py')}
                    item['attempts'].append(result); event(folder,'build',capability=key,attempt=attempt,returncode=build['returncode'])
                    if build['returncode']!=0:
                        build_log=(attempt_folder/'build.log').read_text(encoding='utf-8',errors='replace')[-18000:]
                        result['status']='failed';write_json(state_path,state)
                        from biopack.packaging.runtime_diagnostics import missing_wsl_context
                        context_failure=missing_wsl_context(context,build_log)
                        if context_failure:
                            write_json(attempt_folder/'runtime-context-diagnostic.json',context_failure)
                            raise BioPackError('E_RUNTIME_HOST','Build context exists on the controller but WSL could not read it; inspect runtime-context-diagnostic.json and restore the mount before a new attempt. No method-code repair is attempted.')
                        if any(s in build_log.lower() for s in ('no space left on device','input/output error','error reading from server: eof','cannot connect to the docker daemon')):
                            raise BioPackError('E_RUNTIME_HOST','Container host/storage failure; restore runtime before starting a new recorded attempt. See '+str(attempt_folder/'build.log'))
                        feedback={'stage':'build','log':build_log};continue
                    if direct:
                        built=attempt_folder/'image.sif'
                        digest=sha256(built)
                        image_info={'Id':'sif:'+digest,'Size':built.stat().st_size}
                        tag=None
                        test_image=str(built)
                    else:
                        image_info=json.loads(subprocess.check_output(['docker','image','inspect',tag],text=True))[0]
                        tool['image']=test_image=image_info['Id']
                    result['image_id']=image_info['Id']; result['image_size_bytes']=image_info['Size']
                    from biopack.packaging.dependencies import version_receipt_code,isolated_requirements
                    requirements=isolated_requirements(generated['pip_requirements']) if target.get('python_environment')=='isolated' else generated['pip_requirements']
                    if cap.get('native_python_binding'):
                        from biopack.packaging.native_python import split_requirements,checked_requirements
                        requirements,native_requirements=split_requirements(generated['pip_requirements'],cap['native_python_binding'])
                        if target.get('python_environment')=='isolated':requirements=isolated_requirements(requirements)
                        measured=native_probe(image_info['Id'],cap['native_python_binding']['executable'])
                        checked_requirements(native_requirements,measured)
                        write_json(attempt_folder/'native-installed-versions.json',measured)
                    version_code = version_receipt_code(requirements)
                    if direct:
                        receipt_command = images.exec_sif(runtime, built, ['python', '-c', version_code])
                    else:
                        receipt_command = ['docker', 'run', '--rm', '--network', 'none', '--read-only',
                                           '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                                           '--entrypoint', 'python', image_info['Id'], '-c', version_code]
                    version_process=process(receipt_command,attempt_folder/'installed-versions.json',60)
                    require(version_process['returncode']==0,'E_PAPER_VERSION','Installed distributions do not satisfy declared exact pins')
                    result['installed_versions']=read_json(attempt_folder/'installed-versions.json')
                    for number,request in enumerate(requests):
                        test_folder=attempt_folder/f'test-{number}'
                        try:
                            test=run(key,request,test_folder,runtime,test_image,tool_record=tool,asset_root=method_dir/'assets')
                            result['tests'].append({'request_sha256':sha256(request),'request':str(request),'status':test['status'],'errors':test.get('errors',[]),'output':test_folder.relative_to(folder).as_posix()})
                        except Exception as exc: result['tests'].append({'status':'failed','errors':[{'code':getattr(exc,'code','E_TEST'),'message':str(exc)}]})
                    if not requests:
                        item.update(status='blocked',reason='No valid test request for matched contract; image built but not validated'); result['status']='not_run'; break
                    failed=[t for t in result['tests'] if t['status']!='passed']
                    if failed:
                        if any(e.get('code')=='E_RUNTIME_HOST' for t in failed for e in t.get('errors',[])):
                            result['status']='failed';write_json(state_path,state)
                            raise BioPackError('E_RUNTIME_HOST','Container host could not launch analysis; no model repair is attempted for this host failure')
                        logs='\n'.join(p.read_text(encoding='utf-8',errors='replace')[-12000:] for p in attempt_folder.glob('test-*/logs/*.log'))
                        feedback={'stage':'execution_or_output_validation','failures':failed,'logs':logs[-22000:],'input_descriptors':input_descriptors(requests)}; result['status']='failed'; write_json(state_path,state); continue
                    if input_receipt:verify_preflight(input_receipt)
                    result['status']='passed'; item['status']='passed'
                    if direct:
                        inventory=images.inventory(runtime,built,attempt_folder)
                    else:
                        inventory=environments.probe(image_info['Id'])
                    write_json(method_dir/'software-inventory.json',inventory)
                    if direct:
                        receipt=images.publish_sif(runtime,attempt_folder,method_dir,digest)
                        receipt['sif']['execution']={runtime:'passed'}
                    else:
                        receipt=convert_sif(image_info['Id'],method_dir,cfg) if cfg.get('export',True) else {'docker_archive':{'status':'not_run'},'sif':{'status':'not_run'}}
                    receipt.update(images.recipes(context,method_dir,mode,base,base_info['Id']))
                    write_json(method_dir/'image-artifacts.json',receipt)
                    tool['sif']='image.sif' if receipt['sif']['status']=='passed' else None
                    item['delivery_status']='passed' if images.delivered(receipt,mode) else 'not_run' if not cfg.get('export',True) else 'blocked'
                    bundle={'bundle_version':'1.0.0','tool':tool,'image_id':image_info['Id'],'image_tag':tag,'contract_id':cap['contract_id'],'contract_lifecycle':spec['lifecycle'],'source_evidence':cap['evidence'],'assets':cap['required_assets'],'artifacts':receipt,'validation':{'interface_and_execution':'passed','request_count':len(requests),'request_hashes':[sha256(p) for p in requests],'scientific_fidelity':'not_run','docker':'passed','apptainer':'not_run','singularity':'not_run'},'generation':{'provider':model_config.get('provider','codex'),'adapter_sha256':result['generated_sha256'],'human_modifications':[]},'frozen_contracts_sha256':state['frozen_contracts_sha256']}
                    bundle['image_format']=mode
                    bundle['validation']['docker']='not_run' if direct else 'passed'
                    bundle['validation'][runtime]='passed'
                    bundle['interface_configuration']=active_config()
                    if cap.get('execution_plan'):
                        bundle['execution_plan']=cap['execution_plan']
                        bundle['validation']['contract_mapping']='grounded_model_interpretation'
                        bundle['validation']['input_preflight']='passed'
                    bundle['paper_version_alignment']=cap.get('paper_version_alignment',[])
                    bundle['installed_versions']=result['installed_versions']
                    bundle['software_inventory']=inventory
                    bundle['build_target']=target
                    bundle['environment_recipe_sha256']=environments.recipe_identity(generated,environments.capability_sources(cap,source_report))
                    bundle['environment_reuse']={'status':base_reuse['status'],'parent_image_id':base_info['Id'],'evidence':str(attempt_folder/'environment-reuse.json')}
                    bundle['method_knowledge']=[s['knowledge_match'] for s in source_report['sources'] if s.get('knowledge_match') and s['source_id'] in cap['source_ids']]
                    bundle['interface_sha256']=spec.get('interface_sha256')
                    bundle['generation']['model']=model_config.get('model')
                    bundle['validation']['data_kind']='synthetic' if (method_dir/'validation-inputs/fixture-provenance.json').is_file() else 'see_request_provenance'
                    write_json(method_dir/'bundle.json',bundle); item['bundle']=(method_dir/'bundle.json').relative_to(folder).as_posix(); item['artifacts']=receipt
                    from biopack.packaging.delivery import prepare_delivery
                    prepare_delivery(method_dir/'bundle.json')
                    if cfg.get('register',True):
                        from biopack.registry import register_bundle
                        item['registration']=register_bundle(method_dir/'bundle.json')
                    event(folder,'delivered',capability=key,bundle=item['bundle']); break
                else: item.update(status='failed',reason='Repair budget exhausted')
            except Exception as exc:
                item.update(status='blocked' if getattr(exc,'code','') in ('E_MODEL_UNAVAILABLE','E_MODEL_BUDGET','E_ENVIRONMENT','E_ASSET','E_RUNTIME_HOST','E_CONTRACT_PLAN','E_INPUT_PREFLIGHT') else 'failed',error={'code':getattr(exc,'code','E_AGENT'),'message':str(exc)})
                if getattr(exc,'code','')=='E_RUNTIME_HOST':state['runtime_blocked']=str(exc)
            write_json(state_path,state)
        values=list(state['capabilities'].values())
        state['status']='passed' if values and all(x['status']=='passed' for x in values) else 'partial' if any(x['status']=='passed' for x in values) else 'blocked'
        state['success_scope']='current-input interface execution for generated or reused capabilities; builds, fidelity and each runtime tracked separately'
        state['delivery_status']='passed' if values and all(x.get('delivery_status')=='passed' for x in values) else 'not_run' if not cfg.get('export',True) else 'blocked'
        state['model_usage']=model.usage
    except Exception as exc:
        state.update(status='blocked' if getattr(exc,'code','') in ('E_MODEL_UNAVAILABLE','E_MODEL_BUDGET','E_RUNTIME_HOST') else 'failed',error={'code':getattr(exc,'code','E_AGENT'),'message':str(exc)})
    finally:
        if 'classification' in locals() and 'source_report' in locals():
            write_json(folder/'classification.json',classification)
            record_contract_plans(folder,classification,source_report,state)
            write_diagnostics(folder,classification,source_report,state)
            from biopack.method_docs import write_manual
            write_manual(folder,classification,source_report,goal,state)
        write_json(state_path,state); event(folder,'finish',status=state['status'])
    return state

def run_bundle(bundle_path,request,output,runtime='docker',runtime_helper=None):
    bundle=read_json(bundle_path)
    with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
        if bundle.get('execution_plan'):verify_plan(bundle['execution_plan'])
        if bundle.get('interface_sha256'):
            require(contract(bundle['contract_id']).get('interface_sha256')==bundle['interface_sha256'],'E_FROZEN','Bundle interface hash mismatch')
        return _run_bundle(bundle_path,request,output,runtime,runtime_helper)

def _run_bundle(bundle_path,request,output,runtime='docker',runtime_helper=None):
    path=Path(bundle_path).resolve(); bundle=read_json(path); tool=copy.deepcopy(bundle['tool'])
    if runtime=='docker':
        require(bundle.get('image_format')!='sif','E_RUNTIME','SIF-only bundle requires Apptainer or Singularity')
        image=bundle['image_id']; probe=subprocess.run(['docker','image','inspect',image],capture_output=True,text=True,timeout=30)
        if probe.returncode:
            if any(s in probe.stderr.lower() for s in ('cannot connect','error during connect','pipe/docker','pipe\\docker','is the docker daemon running','read-only file system','input/output error')):
                raise BioPackError('E_RUNTIME_HOST','Docker host is unavailable; no archive load or analysis attempted. '+probe.stderr[-1200:])
            archive=path.parent/bundle['artifacts']['docker_archive']['path']
            require(sha256(archive)==bundle['artifacts']['docker_archive']['sha256'],'E_CHECKSUM','Archive checksum mismatch')
            subprocess.run(['docker','load','-i',str(archive)],check=True)
    else:
        sif=bundle['artifacts']['sif']; require(sif['status']=='passed','E_ASSET','No native SIF in bundle')
        image=str(path.parent/sif['path']); require(sha256(image)==sif['sha256'],'E_CHECKSUM','SIF checksum mismatch')
    return run(tool['tool_id'],request,output,runtime,image,tool_record=tool,asset_root=path.parent/'assets',runtime_helper=runtime_helper)
