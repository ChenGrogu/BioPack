"""Actual installed-wheel GPU transport probes; explicitly not scientific inference."""
from pathlib import Path
import json,time
from biopack import process
from biopack.execution import runtime_command,helper_command
from biopack.common import read_json,write_json,require,sha256
from biopack.hardware import bundle_requirements
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'artifacts/gpb-capability-execution-20261129/gpu-runtime-probe-03'
require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_BUSY','Wait for the analysis attempt to finish')
out.mkdir(exist_ok=False)
for x in ('inputs','assets','run','work','cache','outputs'):(out/x).mkdir()
bp=next((ROOT/'artifacts/gpb-capability-execution-20261129/scanpy-attempt-05/package/methods').glob('*/bundle.json'));b=read_json(bp)
helper=read_json(ROOT/'artifacts/gpb-capability-execution-20261129/gpu-helper-01/report.json')['image_id']
req=dict(execution=dict(cpus=1,memory_mb=4096,seed=17,timeout_seconds=240,network=False));hw=bundle_requirements({}, {'device':'gpu'})
probe='import ctypes,json; c=ctypes.CDLL("libcuda.so.1"); r=c.cuInit(0); n=ctypes.c_int(); q=c.cuDeviceGetCount(ctypes.byref(n)); print(json.dumps(dict(cuInit=r,cuDeviceGetCount=q,device_count=n.value))); assert r==0 and q==0 and n.value>0'
records=[]
for runtime in ('docker','singularity'):
    if runtime=='docker':
        cmd=runtime_command(runtime,b['image_id'],out,out/'outputs',out/'work',out/'cache',req,'probe',b['image_id'],'hardware-probe',hw)
        cmd=cmd[:-6]+['--entrypoint','python',b['image_id'],'-I','-c',probe]
    else:
        cmd=helper_command(runtime,helper,bp.parent/'image.sif',out,out/'outputs',req,'probe',sha256(bp.parent/'image.sif'),'hardware-probe',hw)
        idx=cmd.index('/sif/image.sif'); cmd[idx:idx]=['--bind','/dev/dxg:/dev/dxg:rw','--bind','/usr/lib/wsl:/usr/lib/wsl:ro','--bind','/usr/lib/x86_64-linux-gnu/libdxcore.so:/usr/lib/x86_64-linux-gnu/libdxcore.so:ro']; cmd=cmd[:-6]+['python','-I','-c',probe]
    tick=time.monotonic()
    r=process.run(cmd,capture_output=True,timeout=240)
    (out/(runtime+'.stdout')).write_bytes(r.stdout);(out/(runtime+'.stderr')).write_bytes(r.stderr)
    records.append(dict(runtime=runtime,status='passed' if r.returncode==0 else 'failed',returncode=r.returncode,elapsed_seconds=time.monotonic()-tick,command=cmd))
    write_json(out/'report.json',dict(status='running',scope='CUDA driver initialization only; no model inference',runs=records))
write_json(out/'report.json',dict(status='passed_gpu_transport_only' if all(r['status']=='passed' for r in records) else 'failed',scope='Diagnostic explicit WSL binds; installed wheel; real Docker and native SingularityCE nested nonroot helper; CUDA driver initialization only, no model inference',runs=records))
print([(r['runtime'],r['status']) for r in records])
