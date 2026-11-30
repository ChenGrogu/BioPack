"""Actual native SIF checks in non-root Linux helpers, never bare-HPC claims."""
import json
import subprocess
import time
from pathlib import Path
from biopack.common import write_json,sha256

root=Path(__file__).resolve().parents[1]
base=root/'artifacts/method-workspace'
inputs=root/'artifacts/web-console/jobs/f9a9d24bb979460082f1915277f82e1b/output/methods/tangram_cell_to_location/validation-inputs'
sif=base/'expanded-delivery/image.sif'
records=[]
for runtime,helper in [('apptainer','biopack/sif-builder:1.5.5'),('singularity','biopack/singularity-helper:4.6.0')]:
    target=base/('native-'+runtime);target.mkdir(exist_ok=True)
    command=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
        '--cap-drop','ALL','--security-opt','no-new-privileges','--security-opt','seccomp=unconfined',
        '--cpus','1','--memory','6g','--tmpfs','/tmp:rw,exec,size=4g','-e','HOME=/tmp','--entrypoint',runtime]
    for host,container,mode in [(inputs,'/inputs',',readonly'),(root/'evaluation','/evaluation',',readonly'),(sif,'/sif/image.sif',',readonly'),(target,'/outputs','')]:
        command+=['--mount',f'type=bind,source={host},target={container}{mode}']
    command += [helper,'exec']+(['--unsquash'] if runtime=='apptainer' else [])+['--userns','--containall','--cleanenv','--no-home','--no-eval','--pwd','/outputs',
        '--bind','/inputs:/inputs:ro','--bind','/evaluation:/evaluation:ro','--bind','/outputs:/outputs:rw',str('/sif/image.sif'),'python','/evaluation/tangram_native_usages.py']
    start=time.monotonic()
    with (base/('native-'+runtime+'.log')).open('w',encoding='utf8') as log:
        run=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=600)
    report=target/'native-usage-validation.json'
    checks=json.loads(report.read_text(encoding='utf8'))['checks'] if report.exists() else []
    records.append({'runtime':runtime,'helper':helper,'scope':'non-root Docker Linux helper, not bare-metal/HPC','command':command,'elapsed_seconds':time.monotonic()-start,
        'returncode':run.returncode,'status':'passed' if run.returncode==0 and len(checks)==20 and all(x['status']=='passed' for x in checks) else 'failed',
        'sif_sha256':sha256(sif),'checks':checks})
    write_json(base/'native-runtimes.json',records)
print([(r['runtime'],r['status']) for r in records])
