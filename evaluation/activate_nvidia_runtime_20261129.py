"""Activate the installed runtime only at an idle boundary; retain host evidence."""
from pathlib import Path
import json,sys,time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.development/gpb-0.8.4rc7'))
from biopack import process
from biopack.common import write_json,require,sha256
out=ROOT/'artifacts/gpb-capability-execution-20261129/gpu-host-activation-01';out.mkdir(exist_ok=False)
distro=process.wsl_distribution();require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Unexpected distribution')
require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_BUSY','Active containers prevent activation')
script='''set -euo pipefail
test -z "$(docker ps -q)"
cat /proc/sys/kernel/random/boot_id
test ! -e /etc/docker/daemon.json
nvidia-ctk runtime configure --runtime=docker
dockerd --validate --config-file=/etc/docker/daemon.json
test -z "$(docker ps -q)"
systemctl restart docker
systemctl is-active docker
cat /proc/sys/kernel/random/boot_id
docker info --format '{{.ID}} {{.ServerVersion}}'
'''
(out/'activate.sh').write_text(script,encoding='utf8',newline='\n')
start=time.monotonic()
with (out/'activate.log').open('wb') as log:
    r=process.run(['wsl','-d',distro,'-u','root','--','bash','-lc',script],stdout=log,stderr=process.STDOUT,timeout=90)
record=dict(status='activated' if r.returncode==0 else 'failed',returncode=r.returncode,distro=distro,
    elapsed_seconds=time.monotonic()-start,docker_restart='idle_only',wsl_restart=False,log_sha256=sha256(out/'activate.log'),probes=[])
write_json(out/'report.json',record)
if r.returncode==0:
    image='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064'
    for name,entry,args in [('nvidia-smi','nvidia-smi',['--query-gpu=name,memory.total,driver_version','--format=csv,noheader']),
        ('cuda-driver','python',['-I','-c','import ctypes,json; x=ctypes.CDLL("libcuda.so.1"); r=x.cuInit(0); n=ctypes.c_int(); q=x.cuDeviceGetCount(ctypes.byref(n)); print(json.dumps(dict(cuInit=r,cuDeviceGetCount=q,device_count=n.value))); assert r==0 and q==0 and n.value>0'])]:
        cmd=['docker','run','--rm','--gpus','all','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint',entry,image]+args
        t=time.monotonic();p=process.run(cmd,capture_output=True,timeout=60)
        (out/(name+'.stdout')).write_bytes(p.stdout);(out/(name+'.stderr')).write_bytes(p.stderr)
        record['probes'].append(dict(name=name,status='passed' if p.returncode==0 else 'failed',returncode=p.returncode,elapsed_seconds=time.monotonic()-t,command=cmd))
    record['status']='passed_gpu_visibility_only' if all(x['status']=='passed' for x in record['probes']) else 'failed_gpu_probe'
    record['scientific_analysis']='not_run';write_json(out/'report.json',record)
print(record['status'])
