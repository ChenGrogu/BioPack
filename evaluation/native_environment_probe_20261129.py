"""Real container environment probes. No scientific algorithm or synthetic result."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.packaging.controller import convert_sif


def run(attempt):
    out=Path(f'D:/BioPack/native-environment-probe-20261129-{attempt:02d}');out.mkdir(exist_ok=False)
    native="import numpy,importlib.metadata as m,json;print(json.dumps(dict(numpy=numpy.__version__,method=m.version('pycisTopic'))))"
    code=('import json,sys,subprocess,numpy; '
        f'p=subprocess.run({["/opt/reference-env/bin/python","-I","-c",native]!r},capture_output=True,text=True,check=True); '
        'n=json.loads(p.stdout); assert numpy.__version__=="2.2.6" and n==dict(numpy="1.26.4",method="2.0a0"); '
        'print(json.dumps(dict(status="passed_environment_probe",bridge_executable=sys.executable,bridge_numpy=numpy.__version__,native=n,scientific_analysis=False)))')
    compile(code,'probe','exec')  # syntax only; scientific/container code is not executed here
    (out/'probe.py').write_text(code,encoding='utf8')
    record=dict(status='running',scientific_analysis=False,source_sha256=sha256(__file__));write_json(out/'report.json',record)
    try:
        with process.runtime_session():
            image=json.loads(process.check_output(['docker','image','inspect','biopack/native-python-probe:20261129-02'],text=True,timeout=30))[0]['Id']
            d=process.run(['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','512m','--cpus','1','--entrypoint','python',image,'-c',code],capture_output=True,text=True,timeout=60)
            record['docker']=dict(returncode=d.returncode,stdout=d.stdout,stderr=d.stderr,image_id=image);write_json(out/'report.json',record)
            require(d.returncode==0,'E_PROBE','Docker interpreter probe failed')
            bounded=read_json('D:/BioPack/formal-study-20261125/bounded-sif-calibration-01/report.json')
            sif=convert_sif(image,out/'images',dict(sif_builder_image=bounded['builder_image_id'],build_timeout_seconds=900,sif_tmpfs_mb=4096))
            record['conversion']=sif;write_json(out/'report.json',record);require(sif['sif']['status']=='passed','E_SIF','Probe conversion failed')
            helper=read_json('D:/BioPack/formal-study-20261125/experiment-calibration-selection-04/manifest.json')['singularity_helper']
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--security-opt','seccomp=unconfined','--memory','4096m','--cpus','2','--tmpfs','/tmp:rw,exec,size=4g','-e','HOME=/tmp','--mount',f'type=bind,source={(out/"images/image.sif").resolve()},target=/sif/image.sif,readonly','--entrypoint','singularity',helper,'exec','--userns','--containall','--cleanenv','--no-home','--no-eval','--pwd','/tmp','/sif/image.sif','python','-c',code]
            s=process.run(cmd,capture_output=True,text=True,timeout=300)
            record['singularity']=dict(returncode=s.returncode,stdout=s.stdout,stderr=s.stderr,helper=helper,sif_sha256=sha256(out/'images/image.sif'))
            require(s.returncode==0,'E_PROBE','SIF interpreter probe failed');record['status']='passed_environment_transport'
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_PROBE'),error=str(exc))
    write_json(out/'report.json',record);print(record['status'])
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,required=True);a=p.parse_args()
    sys.exit(0 if run(a.attempt)['status']=='passed_environment_transport' else 1)
