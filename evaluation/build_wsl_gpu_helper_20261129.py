"""Build a separately identified helper for NVIDIA WSL nested SingularityCE."""
from pathlib import Path
from datetime import datetime,timezone
import sys,time,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.development/gpb-0.8.4rc8'))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
out=ROOT/'artifacts/gpb-capability-execution-20261129/gpu-helper-02';out.mkdir(exist_ok=False)
parent=read_json(out.parent/'gpu-helper-01/report.json')['image_id']
process.run(['docker','tag',parent,'biopack/singularity-helper:nvidia-ldconfig-01'],check=True,timeout=30)
lines=['FROM biopack/singularity-helper:nvidia-ldconfig-01','USER 0',"RUN printf '%s\\n' 'bind path = /dev/dxg:/dev/dxg' 'bind path = /usr/lib/wsl:/usr/lib/wsl:ro' 'bind path = /usr/lib/x86_64-linux-gnu/libdxcore.so:/usr/lib/x86_64-linux-gnu/libdxcore.so:ro' >> /etc/singularity/singularity.conf",'USER 65532:65532']
(out/'Dockerfile').write_text('\n'.join(lines)+'\n')
t=time.monotonic()
with (out/'build.log').open('wb') as f:r=process.run(['docker','build','--network','none','-t','biopack/singularity-helper:nvidia-wsl-02',str(out)],stdout=f,stderr=process.STDOUT,timeout=180)
record=dict(status='failed' if r.returncode else 'built_not_runtime_verified',returncode=r.returncode,elapsed_seconds=time.monotonic()-t,created_utc=datetime.now(timezone.utc).isoformat(),parent_image_id=parent,dockerfile_sha256=sha256(out/'Dockerfile'),scope='NVIDIA WSL nested helper only; explicit device and read-only host driver dependencies; original scientific SIF unchanged',basis='gpu-runtime-probe-03 explicit bindings passed actual CUDA initialization; not scientific inference',references=['https://github.com/sylabs/singularity/issues/657','https://apptainer.org/docs/admin/main/configfiles.html'])
if not r.returncode:
    image=json.loads(process.check_output(['docker','image','inspect','biopack/singularity-helper:nvidia-wsl-02'],text=True,timeout=30))[0]
    record.update(image_id=image['Id'],size_bytes=image['Size'])
write_json(out/'report.json',record);print(record)
