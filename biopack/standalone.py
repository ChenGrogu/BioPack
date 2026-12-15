"""Dependency-free offline bundle runner. Copied into each delivery as run.py.

The image runs the frozen input/output validators. This host runner checks paths,
hashes, mounts, runtime status and delivered artifact hashes, without importing a
generated method or needing scientific Python packages on the target host.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import uuid

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def within(root,value):
    path=(root/value).resolve()
    if not path.is_relative_to(root.resolve()): raise ValueError('Bundle path escapes root')
    return path

def ensure_mode(path,mode):
    """DrvFS may expose the required permissions without allowing chmod."""
    try:path.chmod(mode)
    except PermissionError:
        if stat.S_IMODE(path.stat().st_mode) & mode != mode:raise

def docker_user():
    # Match a non-root Linux caller so its temporary files remain removable.
    # Root and Windows callers still run the analysis as an unprivileged UID.
    uid=os.getuid() if hasattr(os,'getuid') else 0
    return f'{uid}:{os.getgid()}' if uid else '65532:65532'

def accelerator_flags(bundle,runtime):
    """Mirror the declared runtime hardware without importing controller packages."""
    if runtime not in ('docker','apptainer','singularity'):
        raise ValueError('Unsupported runtime')
    requirements=bundle.get('tool',{}).get('runtime_requirements')
    if requirements is None:return []  # Historical CPU bundle.
    if not isinstance(requirements,dict) or requirements.get('accelerator') not in ('none','nvidia'):
        raise ValueError('Invalid or unsupported accelerator; no CPU fallback')
    gpu=requirements['accelerator']=='nvidia'
    if requirements.get('gpu_selection')!=('all' if gpu else None):
        raise ValueError('Unsupported GPU selection')
    if not gpu:return []
    return ['--gpus','all'] if runtime=='docker' else ['--nv']

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--bundle',default=str(Path(__file__).with_name('bundle.json'))); p.add_argument('--request',required=True); p.add_argument('--output',required=True); p.add_argument('--runtime',choices=['docker','apptainer','singularity'],default='docker'); args=p.parse_args(argv)
    bundle_path=Path(args.bundle).resolve(); root=bundle_path.parent; bundle=json.loads(bundle_path.read_text(encoding='utf-8'))
    gpu_flags=accelerator_flags(bundle,args.runtime)
    request=Path(args.request).resolve(); req=json.loads(request.read_text(encoding='utf-8')); output=Path(args.output).resolve()
    if req['contract_id']!=bundle['contract_id']: raise ValueError('Contract mismatch')
    if output.exists() and any(output.iterdir()): raise ValueError('Output must be empty')
    output.mkdir(parents=True,exist_ok=True); ensure_mode(output,0o777)
    if args.runtime=='docker':
        if bundle.get('image_format')=='sif': raise ValueError('Use --runtime apptainer or singularity for this SIF-only delivery')
        image=bundle['image_id']
        if subprocess.run(['docker','image','inspect',image],capture_output=True).returncode:
            info=bundle['artifacts']['docker_archive']; archive=within(root,info['path'])
            if digest(archive)!=info['sha256']: raise ValueError('Image archive checksum mismatch')
            subprocess.run(['docker','load','-i',str(archive)],check=True)
            subprocess.run(['docker','image','inspect',image],check=True,stdout=subprocess.DEVNULL)
    else:
        if bundle['artifacts']['sif'].get('status')!='passed': raise ValueError('No verified SIF for this delivery')
        info=bundle['artifacts']['sif']; image=within(root,info['path'])
        if info['status']!='passed' or digest(image)!=info['sha256']: raise ValueError('Native SIF absent or checksum mismatch')
    with tempfile.TemporaryDirectory(prefix='biopack-') as temporary:
        job=Path(temporary); job.chmod(0o755)
        for name in ('inputs','assets','run','work','cache'): (job/name).mkdir(mode=0o777); (job/name).chmod(0o777)
        for role,desc in req['inputs'].items():
            if not role.replace('_','').isalnum(): raise ValueError('Invalid input role')
            source=(request.parent/desc['path']).resolve()
            if digest(source)!=desc['sha256']: raise ValueError('Input checksum mismatch: '+role)
            target=job/'inputs'/(role+source.suffix); shutil.copyfile(source,target); target.chmod(0o644); desc['path']='/inputs/'+target.name
            if desc.get('index'):
                idx=(request.parent/desc['index']).resolve(); target=job/'inputs'/(role+'.index'); shutil.copyfile(idx,target); desc['index']='/inputs/'+target.name
        for asset in bundle['assets']:
            source=within(root/'assets',asset['filename'])
            if digest(source)!=asset['sha256']: raise ValueError('Asset checksum mismatch')
            target=within(job/'assets',asset['filename']); target.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(source,target); target.chmod(0o644)
        (job/'run/request.json').write_text(json.dumps(req),encoding='utf-8')
        mounts=[(job/'inputs','/inputs',True),(job/'assets','/assets',True),(job/'run','/run',True),(output,'/outputs',False),(job/'work','/work',False),(job/'cache','/cache',False)]
        env={'BIOPACK_TOOL':bundle['tool']['tool_id'],'BIOPACK_IMAGE_ID':bundle['image_id'],'BIOPACK_ORIGINAL_REQUEST_SHA256':digest(request),'HOME':'/work','TMPDIR':'/work','XDG_CACHE_HOME':'/cache','NUMBA_CACHE_DIR':'/cache/numba','OMP_NUM_THREADS':str(req['execution']['cpus']),'OPENBLAS_NUM_THREADS':str(req['execution']['cpus'])}
        name='biopack-'+uuid.uuid4().hex
        if args.runtime=='docker':
            cmd=['docker','run','--rm','--name',name,'--read-only','--network','none','--user',docker_user(),'--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m','--workdir','/work']
            cmd+=gpu_flags
            for host,target,ro in mounts: cmd+=['--mount',f'type=bind,source={host},target={target}'+(',readonly' if ro else '')]
            for key,value in env.items(): cmd+=['-e',key+'='+value]
            cmd+=[str(image),'run','--request','/run/request.json','--output','/outputs']
        else:
            cmd=[args.runtime,'exec','--containall','--cleanenv','--no-home','--no-eval','--net','--network','none','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb']*1024*1024),'--pwd','/work']
            cmd+=gpu_flags
            for host,target,ro in mounts: cmd+=['--bind',f'{host}:{target}'+(':ro' if ro else ':rw')]
            for key,value in env.items(): cmd+=['--env',key+'='+value]
            cmd+=[str(image),'biotool','run','--request','/run/request.json','--output','/outputs']
        (output/'logs').mkdir(exist_ok=True)
        # Keep the destination empty for the image's protocol executor.
        log=job/'runtime.log'
        try:
            (output/'logs').rmdir()
            with log.open('w',encoding='utf-8') as stream:
                proc=subprocess.Popen(cmd,stdout=stream,stderr=subprocess.STDOUT)
                try: code=proc.wait(timeout=req['execution']['timeout_seconds'])
                except (subprocess.TimeoutExpired,KeyboardInterrupt):
                    if args.runtime=='docker': subprocess.run(['docker','kill',name],capture_output=True)
                    proc.kill(); proc.wait(); raise
            result=json.loads((output/'result.json').read_text(encoding='utf-8'))
            if code or result['status']!='passed': raise RuntimeError('Analysis failed; inspect result.json and logs')
            for artifact in result['outputs'].values():
                if digest(within(output,artifact['path']))!=artifact['sha256']: raise ValueError('Output checksum mismatch')
            provenance=json.loads((output/'provenance.json').read_text(encoding='utf-8'))
            provenance.update(runtime=args.runtime,delivery_runner_sha256=digest(__file__),offline=True,host_validation='hashes and paths; scientific content checked inside frozen image')
            provenance['requested_hardware']=bundle.get('tool',{}).get('runtime_requirements')
            provenance['launcher_gpu_transport']={'flags':gpu_flags,'gpu_memory_limit_mb':None,'scope':'Runtime flags requested; device access requires actual analysis evidence'}
            if args.runtime=='docker':provenance['runtime_user']=docker_user()
            (output/'provenance.json').write_text(json.dumps(provenance,indent=2),encoding='utf-8')
            print(json.dumps(result,indent=2)); return 0
        finally:
            (output/'logs').mkdir(exist_ok=True)
            if log.exists(): shutil.copyfile(log,output/'logs/runtime.log')

if __name__=='__main__':
    try: raise SystemExit(main())
    except Exception as error: print(json.dumps({'status':'failed','error':str(error)})); raise SystemExit(1)
