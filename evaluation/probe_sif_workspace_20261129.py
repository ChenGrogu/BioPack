"""Probe the existing SIF helper's writable workspace, never a scientific fit."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.execution import helper_command
from evaluation.bounded_native_container_v3 import run as bounded_run


def run(output, sif_path=None, payload_bytes=16384):
    require(type(payload_bytes) is int and 16384<=payload_bytes<=128*1024*1024 and payload_bytes%256==0,'E_PARAMETER','Bounded multiple-of-256 probe payload required')
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    source=Path('D:/BioPack/native-environment-probe-20261129-02')
    previous=read_json(source/'report.json');sif=Path(sif_path).resolve() if sif_path else source/'images/image.sif'
    require(sha256(sif)==previous['singularity']['sif_sha256'],'E_CHECKSUM','Probe SIF changed')
    helper=previous['singularity']['helper'];job=out/'job'
    for name in ('inputs','assets','work','cache','run'):(job/name).mkdir(parents=True)
    req=dict(execution=dict(cpus=1,memory_mb=4096,seed=17,timeout_seconds=180,network=False))
    write_json(job/'run/request.json',req);result=out/'output';result.mkdir()
    code='''import json,os,tempfile,socket
from pathlib import Path
rows={}
for name in ("/tmp","/work","/cache","/dev/shm"):
 s=os.statvfs(name);rows[name]=dict(total_bytes=s.f_blocks*s.f_frsize,available_bytes=s.f_bavail*s.f_frsize)
with tempfile.TemporaryDirectory(dir="/tmp",prefix="biopack-workspace-probe-") as folder:
 p=Path(folder);(p/"probe.bin").write_bytes(bytes(range(256))*(_PAYLOAD//256))
 assert (p/"probe.bin").stat().st_size==_PAYLOAD
 s=socket.socket(socket.AF_UNIX);s.bind(str(p/"probe.sock"));s.close()
 rows["probe"]=dict(writable_bytes=_PAYLOAD,unix_socket=True)
Path('/outputs/workspace.json').write_text(json.dumps(rows),encoding='utf-8')
print("BIOPACK_WORKSPACE="+json.dumps(rows))
'''
    code='_PAYLOAD='+str(payload_bytes)+'\n'+code
    cmd=helper_command('singularity',helper,str(sif),job,result,req,'workspace-probe',previous['docker']['image_id'],sha256(job/'run/request.json'))
    name_index=cmd.index('--name');del cmd[name_index:name_index+2]  # The bounded runner owns the sole container name.
    require(cmd[-6:]==['biotool','run','--request','/run/request.json','--output','/outputs'],'E_COMMAND','Unexpected helper command layout')
    cmd=cmd[:-6]+['python','-I','-c',code]
    # The bounded launcher requires --entrypoint immediately before the image.
    # Transport bind options may precede it; their contents remain unchanged.
    entry=cmd.index('--entrypoint');program=cmd[entry+1]
    del cmd[entry:entry+2]
    image_index=cmd.index(helper)
    cmd[image_index:image_index]=['--entrypoint',program]
    record=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),scientific_fits=0,
        scope='Bounded workspace write and Unix-socket infrastructure probe; not full-input SIF analysis',payload_bytes=payload_bytes,
        controller_changed=False,method_adapter_changed=False,sif=str(sif),sif_sha256=sha256(sif),helper=helper,
        concurrent_analysis='The existing frozen pycisTopic trial continues unchanged; no claim of uncontended timing')
    def save():write_json(out/'report.json',record)
    save()
    try:
        with process.runtime_session(),(out/'runtime.log').open('w',encoding='utf8') as log:
            r=bounded_run(cmd,log,180,record,checkpoint=save)
        require(r.returncode==0,'E_WORKSPACE','Workspace probe failed; retain log')
        measurement=result/'workspace.json'
        require(measurement.is_file(),'E_WORKSPACE','No completed workspace receipt')
        values=read_json(measurement)
        require(set(values)=={'/tmp','/work','/cache','/dev/shm','probe'} and values['probe']=={'writable_bytes':payload_bytes,'unix_socket':True},'E_WORKSPACE','Incomplete workspace probe')
        require(all(type(values[p]['available_bytes']) is int and 0<=values[p]['available_bytes']<=values[p]['total_bytes'] for p in ('/tmp','/work','/cache','/dev/shm')),'E_WORKSPACE','Invalid space measurement')
        record.update(status='passed_workspace_probe',workspace=values,measurement_sha256=sha256(measurement),
            measurement_transport='Bound JSON file; stdout is diagnostic only',full_input_capacity='not_proven')
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_WORKSPACE'),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(record['status'])
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--sif');p.add_argument('--payload-bytes',type=int,default=16384);a=p.parse_args();run(a.output,a.sif,a.payload_bytes)
