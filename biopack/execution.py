from pathlib import Path
import contextlib
import copy
import importlib.metadata
import json
import os
import platform
import shutil
from biopack import process as subprocess
import time
import uuid
from biopack.common import ROOT, BioPackError, read_json, write_json, sha256, resolve, require, plugin, tools_registry
from biopack.validation import validate_inputs,validate_output
from biopack.runtime_evidence import read_report, preserve_reports, atomic_json, copy_runtime_log

def get_tool(name,cid=None):
    matches=[t for t in tools_registry() if t['tool_id']==name]
    require(len(matches)==1,'E_TOOL',f'Unknown tool: {name}')
    tool=matches[0]
    require(cid is None or tool['contract_id']==cid,'E_INCOMPATIBLE','Tool contract mismatch')
    return tool

def auxiliary_checksums(metadata):
    """Hash explicitly registered adapter resources inside the project bundle."""
    paths=metadata.get('adapter_auxiliary_files')
    if paths is None:
        paths=['biopack/edger.R'] if metadata['package']=='edgeR' else []
    result={}
    for name in paths:
        path=(ROOT/name).resolve()
        require(not Path(name).is_absolute() and path.is_relative_to(ROOT.resolve()),
                'E_PATH','Adapter resource must remain inside the bundle')
        require(path.is_file(),'E_INPUT_MISSING','Registered adapter resource missing')
        result[name.removeprefix('biopack/')]=sha256(path)
    return result

def execute(tool,request_path,output,runtime='local'):
    """Trusted fixed adapters only. Local mode is development, never container evidence."""
    started=time.monotonic(); output=Path(output).resolve()
    require(not output.exists() or not any(output.iterdir()),'E_OUTPUT_EXISTS','Refusing to reuse a nonempty output directory')
    output.mkdir(parents=True,exist_ok=True); (output/'logs').mkdir(exist_ok=True)
    req=read_json(request_path); metadata=get_tool(tool,req['contract_id'])
    result={'protocol_version':'1.0.0','contract_id':req['contract_id'],'task_id':req['contract_id'].split('/')[0],'profile_id':req['contract_id'].split('/')[1].split('@')[0],'tool':tool,'version':metadata['version'],'status':'failed','outputs':{},'warnings':[],'errors':[]}
    provenance={'source':metadata['source'],'entrypoint':metadata['original_entrypoint'],'adapter':metadata['adapter'],'adapter_sha256':sha256(ROOT/'biopack/methods.py'),'request_sha256':os.environ.get('BIOPACK_ORIGINAL_REQUEST_SHA256',sha256(request_path)),'parameters':req['parameters'],'runtime':runtime,'runtime_evidence':os.environ.get('BIOPACK_RUNTIME_EVIDENCE'),'requested_resources':req['execution'],'enforced_resources':json.loads(os.environ.get('BIOPACK_ENFORCED_RESOURCES','{}')),'image':os.environ.get('BIOPACK_IMAGE_ID'),'assets':metadata['assets'],'inputs':{k:{'sha256':d['sha256'],'semantic_type':d['semantic_type']} for k,d in req['inputs'].items()},'preprocessing':[],'dependencies':{},'human_interventions':[],'cache':{'used':False},'cost':None,'peak_memory_bytes':None}
    try:
        if metadata.get('native_python_binding'):
            provenance['native_python_binding']=metadata['native_python_binding']
            provenance['native_binding_scope']='Pinned build-time interpreter/version binding; per-run scientific fidelity is checked separately'
        if metadata.get('execution_plan'):
            from biopack.packaging.contracts import verify_plan
            verify_plan(metadata['execution_plan'])
            provenance['contract_plan_sha256']=metadata['execution_plan']['plan_sha256']
            provenance['planned_transformations']=metadata['execution_plan']['mapping']['inputs']
            provenance['mapping_evidence_level']='model_interpretation_with_literal_source_grounding'
        spec,data=validate_inputs(req,Path(request_path).parent)
        if metadata['package'] not in ('biopack','edgeR'):
            require(importlib.metadata.version(metadata['package'])==metadata['version'],'E_VERSION','Installed original-method version differs from registry')
        adapter_function=plugin(metadata['adapter'])
        import inspect
        adapter_source=inspect.getsourcefile(adapter_function)
        if adapter_source: provenance['adapter_sha256']=sha256(adapter_source)
        provenance['adapter_auxiliary_sha256']=auxiliary_checksums(metadata)
        for package in ('numpy','scipy','anndata','scanpy','scikit-learn','pydeseq2'):
            try: provenance['dependencies'][package]=importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError: pass
        with (output/'logs/adapter.log').open('w',encoding='utf-8') as log, contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
            core,transformations=adapter_function(req,data,output)
        provenance['preprocessing']=transformations
        validate_output(req,data,core,output)
        result['outputs']['core']=core; result['status']='passed'
        if spec['lifecycle']!='validated': result['warnings'].append('Experimental draft contract: execution passed, full profile lifecycle is not validated')
    except Exception as exc:
        result['errors'].append({'code':getattr(exc,'code','E_EXECUTION'),'message':str(exc)})
        with (output/'logs/error.log').open('w',encoding='utf-8') as log:
            import traceback; traceback.print_exc(file=log)
    finally:
        provenance['elapsed_seconds']=time.monotonic()-started
        write_json(output/'provenance.json',provenance); write_json(output/'result.json',result)
    return result

def runtime_command(runtime,image,staging,output,work,cache,req,tool,image_id,original_hash,runtime_requirements=None):
    from biopack.hardware import nvidia_required
    gpu=nvidia_required(runtime_requirements)
    mounts=[(staging/'inputs','/inputs',True),(staging/'assets','/assets',True),(staging/'run','/run',True),(output,'/outputs',False),(work,'/work',False),(cache,'/cache',False)]
    env={'BIOPACK_TOOL':tool,'BIOPACK_IMAGE_ID':image_id,'BIOPACK_ORIGINAL_REQUEST_SHA256':original_hash,'HOME':'/work','TMPDIR':'/work','XDG_CACHE_HOME':'/cache','NUMBA_CACHE_DIR':'/cache/numba','OMP_NUM_THREADS':str(req['execution']['cpus']),'OPENBLAS_NUM_THREADS':str(req['execution']['cpus'])}
    if runtime=='docker':
        env['BIOPACK_ENFORCED_RESOURCES']=json.dumps({'cpus':req['execution']['cpus'],'memory_mb':req['execution']['memory_mb'],'network':False,'rootfs':'read_only','uid':65532})
        cmd=['docker','run','--rm','--name','biopack-'+uuid.uuid4().hex,'--read-only','--network','none','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m','--workdir','/work']
        if gpu:
            cmd+=['--gpus','all']
            limits=json.loads(env['BIOPACK_ENFORCED_RESOURCES'])
            limits.update(accelerator='nvidia',gpu_visibility='all_requested',gpu_memory_limit_mb=None)
            env['BIOPACK_ENFORCED_RESOURCES']=json.dumps(limits)
        if os.environ.get('BIOPACK_CONSOLE_JOB_ID'):
            cmd += ['--label', 'biopack.console.job=' + os.environ['BIOPACK_CONSOLE_JOB_ID']]
        for host,target,ro in mounts: cmd+=['--mount',f'type=bind,source={host},target={target}'+(',readonly' if ro else '')]
        for key,val in env.items(): cmd+=['-e',f'{key}={val}']
        return cmd+[image,'run','--request','/run/request.json','--output','/outputs']
    require(runtime in ('apptainer','singularity'),'E_RUNTIME','Unknown runtime')
    require(Path(image).is_file(),'E_ASSET','Native SIF path absent')
    env['BIOPACK_ENFORCED_RESOURCES']=json.dumps({'status':'requested_runtime_flags_not_independently_measured','cpus':req['execution']['cpus'],'memory_mb':req['execution']['memory_mb'],'network':False})
    if gpu:
        limits=json.loads(env['BIOPACK_ENFORCED_RESOURCES'])
        limits.update(accelerator='nvidia',gpu_visibility='runtime_nv_flag_requested',gpu_memory_limit_mb=None)
        env['BIOPACK_ENFORCED_RESOURCES']=json.dumps(limits)
    envfile=staging/'runtime.env'
    import shlex
    envfile.write_text('\n'.join(f'{k}={shlex.quote(v)}' for k,v in env.items())+'\n',encoding='utf-8')
    cmd=[runtime,'exec','--containall','--cleanenv','--no-home','--no-eval','--net','--network','none','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb']*1024*1024),'--pwd','/work','--env-file',str(envfile)]
    if gpu: cmd+=['--nv']
    for host,target,ro in mounts: cmd+=['--bind',f'{host}:{target}'+(':ro' if ro else ':rw')]
    return cmd+[str(Path(image).resolve()),'biotool','run','--request','/run/request.json','--output','/outputs']

def helper_command(runtime,helper,image,job,output,req,tool,image_id,original_hash,runtime_requirements=None):
    """Run native SIF through a non-root Linux runtime inside Docker on Windows.

    The outer Docker sandbox enforces network/cgroup limits. Native --unsquash
    avoids needing a FUSE device or privileged container. This is recorded as
    nested-runtime evidence, not bare-metal/HPC validation.
    """
    command=runtime_command('docker',helper,job,output,job/'work',job/'cache',req,tool,image_id,original_hash,runtime_requirements)
    # Remove the Docker-image command; retain all read-only inputs and limits.
    command=command[:-6]
    prefix='APPTAINERENV_' if runtime=='apptainer' else 'SINGULARITYENV_'
    scratch_mb=min(8192,req['execution']['memory_mb'])
    for i,token in enumerate(command):
        if token=='-e' and command[i+1].startswith('BIOPACK_ENFORCED_RESOURCES='):
            limits=json.loads(command[i+1].split('=',1)[1])
            limits.update(helper_private_tmpfs_mb=scratch_mb,helper_inner_tmp_bind=True,helper_unpack_storage='anonymous_volume')
            command[i+1]='BIOPACK_ENFORCED_RESOURCES='+json.dumps(limits)
    extra=[]
    for i,token in enumerate(command):
        if token=='-e': extra+=['-e',prefix+command[i+1]]
    # SIF extraction is helper infrastructure, not analysis scratch. Store the
    # expanded rootfs on a private anonymous Docker volume. The outer --rm
    # deletes it with the container. Do not pass these paths to the inner job.
    unpack_env = 'APPTAINER_TMPDIR' if runtime == 'apptainer' else 'SINGULARITY_TMPDIR'
    extra += ['--mount', 'type=volume,target=/var/tmp', '-e', 'TMPDIR=/var/tmp',
              '-e', unpack_env + '=/var/tmp']
    # The inner contained runtime otherwise substitutes its small session /tmp.
    # Keep scratch on private Linux tmpfs for Unix sockets, with an explicit
    # upper bound. Docker's job memory limit still applies to used tmpfs pages.
    command+=extra+['--security-opt','seccomp=unconfined','--tmpfs',f'/tmp:rw,exec,size={scratch_mb}m','--entrypoint',runtime,'--mount',f'type=bind,source={Path(image).resolve()},target=/sif/image.sif,readonly',helper,'exec','--unsquash','--userns','--containall','--cleanenv','--no-home','--no-eval','--pwd','/work']
    if runtime=='singularity': command.remove('--unsquash')  # CE automatically extracts without a FUSE device.
    from biopack.hardware import nvidia_required
    if nvidia_required(runtime_requirements): command+=['--nv']
    for path,mode in (('/inputs','ro'),('/assets','ro'),('/run','ro'),('/outputs','rw'),('/work','rw'),('/cache','rw'),('/tmp','rw')): command+=['--bind',f'{path}:{path}:{mode}']
    return command+['/sif/image.sif','biotool','run','--request','/run/request.json','--output','/outputs']

def run(tool,request,output,runtime,image=None,tool_record=None,asset_root=None,runtime_helper=None):
    request=Path(request).resolve(); output=Path(output).resolve(); req=read_json(request)
    metadata=tool_record or get_tool(tool,req['contract_id'])
    if tool_record is None and metadata.get('bundle'):
        require(image is None,'E_IMAGE','Registered bundles select immutable images; use the bundle record')
        from biopack.packaging.controller import run_bundle
        return run_bundle(metadata['bundle'],request,output,runtime,runtime_helper)
    require(metadata['contract_id']==req['contract_id'],'E_INCOMPATIBLE','Bundle capability contract mismatch')
    from biopack.hardware import nvidia_required
    nvidia_required(metadata.get('runtime_requirements'))
    require(tool_record is None or runtime!='local','E_RUNTIME','Generated adapters must execute in containers')
    spec,data=validate_inputs(req,request.parent)
    require(runtime!='local' or image is None,'E_RUNTIME','Local execution does not accept image')
    if runtime=='local': return execute(tool,request,output,'local-development')
    require(subprocess.runtime_available('docker' if runtime_helper else runtime),'E_RUNTIME_MISSING',f'{runtime} not found')
    require(not runtime_helper or runtime in ('apptainer','singularity'),'E_RUNTIME','Helper only applies to SIF runtimes')
    require(not output.exists() or not any(output.iterdir()),'E_OUTPUT_EXISTS','Output must be empty')
    image=image or (metadata['image'] if runtime=='docker' else metadata['sif'])
    require(image,'E_ASSET','No built image registered')
    if runtime=='docker':
        inspect=subprocess.run(['docker','image','inspect',image,'--format','{{.Id}}'],capture_output=True,text=True)
        require(inspect.returncode==0,'E_IMAGE','Image not present; build before running')
        image_id=inspect.stdout.strip(); image=image_id
    else: image_id=sha256(image)
    job=Path(os.environ.get('BIOPACK_JOB_ROOT',Path.home()/'.biopack/runtime-jobs')).resolve()/uuid.uuid4().hex
    for folder in ('inputs','assets','run','work','cache'): (job/folder).mkdir(parents=True)
    for asset in metadata.get('assets',[]):
        require(asset_root is not None,'E_ASSET','Bundle asset root required')
        source=resolve(asset_root,asset['filename'])
        require(source.is_relative_to(Path(asset_root).resolve()) and source.is_file(),'E_ASSET','Asset missing/outside bundle')
        require(sha256(source)==asset['sha256'],'E_CHECKSUM','Asset checksum mismatch')
        destination=job/'assets'/asset['filename']; destination.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(source,destination)
    output.mkdir(parents=True,exist_ok=True)
    for folder in (output,job/'work',job/'cache'):
        try: folder.chmod(0o777)
        except OSError: pass
    staged=copy.deepcopy(req)
    for name,d in staged['inputs'].items():
        original=resolve(request.parent,d['path']); destination=job/'inputs'/f'{name}{original.suffix}'
        shutil.copyfile(original,destination); d['path']='/inputs/'+destination.name
        if d.get('index'):
            idx=resolve(request.parent,d['index']); shutil.copyfile(idx,job/'inputs'/f'{name}.index'); d['index']=f'/inputs/{name}.index'
    write_json(job/'run/request.json',staged); shutil.copyfile(request,job/'run/original-request.json')
    helper_info=None
    if runtime_helper:
        helper_info=json.loads(subprocess.check_output(['docker','image','inspect',runtime_helper],text=True))[0]
        cmd=helper_command(runtime,helper_info['Id'],image,job,output,req,tool,image_id,sha256(request),metadata.get('runtime_requirements'))
    else: cmd=runtime_command(runtime,image,job,output,job/'work',job/'cache',req,tool,image_id,sha256(request),metadata.get('runtime_requirements'))
    started=time.monotonic(); stdout=job/'runtime.log'; code=None; retained=None
    try:
        with stdout.open('w',encoding='utf-8') as log:
            process=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
            try: code=process.wait(timeout=req['execution']['timeout_seconds'])
            except (subprocess.TimeoutExpired,KeyboardInterrupt) as exc:
                if cmd[0]=='docker': subprocess.run(['docker','kill',cmd[cmd.index('--name')+1]],capture_output=True)
                process.kill(); code=process.wait()
                raise BioPackError('E_CANCELLED' if isinstance(exc,KeyboardInterrupt) else 'E_TIMEOUT',str(exc))
        # This is the outer runtime/transport exit, not an inferred native-method exit.
        require(not (cmd[0]=='docker' and code==125),'E_RUNTIME_HOST',f'Docker could not launch the container (125); inspect host storage/mounts and {stdout}')
        require((output/'result.json').exists(),'E_EXECUTION',f'Runtime failed ({code}); see {stdout}')
        result=read_report(output,'result.json')
        require(result.get('status') in ('passed','failed'),'E_OUTPUT','Runtime result status must be passed or failed')
        require(code==0 or result['status']=='failed','E_EXECUTION',f'Nonzero runtime exit with inconsistent result ({code})')
        if result['status']=='passed': validate_output(req,data,result['outputs']['core'],output)
        prov=read_report(output,'provenance.json')
        retained,_=preserve_reports(output,stdout)
        result['original_runtime_reports']=retained
        prov['original_runtime_reports']=retained
        if result['status']=='failed':
            result['outputs']={}
        result.update(runtime=runtime,image_id=image_id,runtime_process_returncode=code)
        version_command=['docker','run','--rm','--network','none','--entrypoint',runtime,helper_info['Id'],'--version'] if helper_info else [runtime,'--version']
        prov['runtime']=runtime; prov['runtime_version']=subprocess.run(version_command,capture_output=True,text=True).stdout.strip(); prov['runtime_elapsed_seconds']=time.monotonic()-started
        prov['runtime_process_returncode']=code
        prov['runtime_requirements']=metadata.get('runtime_requirements',{'accelerator':'none','selection_source':'historical_bundle'})
        prov['runtime_scope']='native_sif_inside_nonroot_docker_helper' if helper_info else 'direct_runtime_in_wsl' if subprocess.wsl_distribution() else 'direct_runtime'
        prov['runtime_backend']={'wsl_distribution':subprocess.wsl_distribution()}
        if helper_info: prov['runtime_helper_image_id']=helper_info['Id']; prov['isolation_note']='Outer Docker enforces network/cgroups; nested unprivileged user namespace uses seccomp=unconfined and unsquash, no FUSE or privileged mode'
        copy_runtime_log(output,stdout)
        atomic_json(output/'provenance.json',prov)
        atomic_json(output/'result.json',result)
        return result
    except Exception as exc:
        # Preserve exact produced bytes before replacing the host-level status.
        if retained is None: retained,_=preserve_reports(output,stdout if stdout.is_file() else None)
        try:
            if stdout.is_file(): copy_runtime_log(output,stdout)
        except (OSError,BioPackError): pass  # raw host log is retained above
        result={'contract_id':req['contract_id'],'tool':tool,'status':'failed','runtime':runtime,'errors':[{'code':getattr(exc,'code','E_EXECUTION'),'message':str(exc)}],'outputs':{},'runtime_process_returncode':code,'original_runtime_reports':retained}
        atomic_json(output/'provenance.json',{'request_sha256':sha256(request),'image_id':image_id,'runtime':runtime,'command':cmd,'elapsed_seconds':time.monotonic()-started,'runtime_process_returncode':code,'original_runtime_reports':retained})
        atomic_json(output/'result.json',result)
        return result


def build(output):
    output=Path(output).resolve(); output.mkdir(parents=True,exist_ok=True)
    start=time.monotonic(); cmd=['docker','build','--network','default','-f',str(ROOT/'runtimes/Dockerfile'),'-t','biopack/core:0.1.0',str(ROOT)]
    record={'oci':{'status':'not_run'},'sif':{'status':'not_run'},'repairs':[],'model_calls':0,'model_cost':None}
    try:
        with (output/'build.log').open('w',encoding='utf-8') as log:
            proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1200)
        require(proc.returncode==0,'E_BUILD','Docker build failed; see build.log')
        info=json.loads(subprocess.check_output(['docker','image','inspect','biopack/core:0.1.0'],text=True))[0]
        base=json.loads(subprocess.check_output(['docker','image','inspect','python:3.11-slim'],text=True))[0]
        record['oci']={'status':'passed','image_id':info['Id'],'repo_digests':info.get('RepoDigests',[]),'size_bytes':info['Size'],'tag':'biopack/core:0.1.0','base_image_id':base['Id'],'base_repo_digests':base.get('RepoDigests',[]),'note':'Local image ID is not a registry digest','dockerfile_sha256':sha256(ROOT/'runtimes/Dockerfile'),'dependency_lock_sha256':sha256(ROOT/'requirements.lock')}
        converter=subprocess.runtime_available('apptainer') or subprocess.runtime_available('singularity')
        if converter:
            archive=output/'core.docker.tar'; subprocess.run(['docker','save','-o',str(archive),info['Id']],check=True,timeout=300)
            sif=output/'core.sif'
            with (output/'sif-build.log').open('w') as log: converted=subprocess.run([converter,'build',str(sif),'docker-archive://'+str(archive)],stdout=log,stderr=subprocess.STDOUT,timeout=600)
            record['sif']={'status':'passed' if converted.returncode==0 else 'failed','path':str(sif),'sha256':sha256(sif) if sif.exists() else None,'converter':subprocess.check_output([converter,'--version'],text=True).strip(),'oci_archive_sha256':sha256(archive),'execution':'not_run'}
        else: record['sif']={'status':'blocked','reason':'Apptainer/SingularityCE converter not installed','next_command':'docker save -o artifacts/core.docker.tar biopack/core:0.1.0 && apptainer build artifacts/core.sif docker-archive://artifacts/core.docker.tar'}
    except Exception as exc: record['oci']={'status':'failed','code':getattr(exc,'code','E_BUILD'),'reason':str(exc)}
    record['elapsed_seconds']=time.monotonic()-start; write_json(output/'images.json',record)
    return record
