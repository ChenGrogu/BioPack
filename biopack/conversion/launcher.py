"""Offline conversion launcher; standard library only, no model calls.

Copied to each new method delivery as convert.py. The shared conversion component
can live beside the method or be selected with --component /path/to/component.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))


def checked(root,relative,digest):
    path=(root/relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file() or sha(path)!=digest:
        raise ValueError('Conversion component checksum or path mismatch: '+str(relative))
    return path


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['inspect','convert']);p.add_argument('--input',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--spec',type=Path)
    p.add_argument('--component',type=Path,default=Path(os.environ.get('BIOPACK_CONVERSION_HOME',Path(__file__).parent/'conversion')))
    p.add_argument('--runtime',choices=['docker','singularity','apptainer'],default='docker')
    args=p.parse_args(argv);component=args.component.resolve();cfg=read(component/'runtime.json')
    for file in cfg['scripts']:checked(component,file['path'],file['sha256'])
    source=args.input.resolve(strict=True);output=args.output.resolve()
    if output.exists():raise ValueError('Choose a new output location')
    output.parent.mkdir(parents=True,exist_ok=True)
    uid=os.getuid() if hasattr(os,'getuid') and os.getuid() else 65532
    gid=os.getgid() if hasattr(os,'getgid') and os.getuid() else 65532
    spec=read(args.spec) if args.spec else {}
    if any(k in spec for k in ('sidecar_path','companion_path')):
        raise ValueError('Use CSV companion.h5ad directly, or the web conversion sidecar upload; container paths are not accepted in CLI specs')
    with tempfile.TemporaryDirectory(prefix='biopack-conversion-') as tmp:
        config=Path(tmp)/'spec.json';config.write_text(json.dumps(spec),encoding='utf8');config.chmod(0o644);Path(tmp).chmod(0o755)
        mounts=[(source.parent,'/inputs',True),(component,'/converter',True),(config,'/spec.json',True),(output.parent,'/outputs',False)]
        command=['/converter/engine.py',args.action,'--input','/inputs/'+source.name,'--output','/outputs/'+output.name,'--spec','/spec.json']
        if args.runtime=='docker':
            probe=subprocess.run(['docker','image','inspect',cfg['image_id']],capture_output=True)
            if probe.returncode:
                archive=checked(component,cfg['docker_archive'],cfg['docker_archive_sha256'])
                subprocess.run(['docker','load','--input',str(archive)],check=True)
            actual=subprocess.check_output(['docker','image','inspect',cfg['image_id'],'--format','{{.Id}}'],text=True).strip()
            if actual!=cfg['image_id']:raise ValueError('Converter image identity mismatch')
            cmd=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--user',f'{uid}:{gid}','--cpus','2','--memory','8g','--pids-limit','256','--tmpfs','/tmp:rw,size=4g']
            for path,target,ro in mounts:cmd+=['--mount',f'type=bind,source={path},target={target}'+(',readonly' if ro else '')]
            cmd+=['--env','OPENBLAS_NUM_THREADS=1','--env','PYTHONDONTWRITEBYTECODE=1','--entrypoint','python',cfg['image_id'],*command]
        else:
            sif=checked(component,cfg['sif'],cfg['sif_sha256'])
            cmd=[args.runtime,'exec','--containall','--cleanenv','--no-home','--net','--network','none']
            for path,target,ro in mounts:cmd+=['--bind',f'{path}:{target}'+(':ro' if ro else '')]
            cmd+=['--env','OPENBLAS_NUM_THREADS=1','--env','PYTHONDONTWRITEBYTECODE=1',str(sif),'python',*command]
        result=subprocess.run(cmd)
        if result.returncode:raise RuntimeError('Conversion failed; see container output')
    receipt=read(output if args.action=='inspect' else output/'conversion.json')
    if args.action=='convert':
        for f in receipt['files']:checked(output,f['path'],f['sha256'])
    print(json.dumps({'status':'passed','output':str(output),'image_id':cfg['image_id'],'runtime':args.runtime}))
    return 0


if __name__=='__main__':raise SystemExit(main())
