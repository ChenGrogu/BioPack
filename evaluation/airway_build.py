"""Reuse the fixed scientific environment for a development paired-mode image.

Only allowlisted source/resources enter the context. No operator configuration,
credentials, runtime database or downloaded third-party code is copied.
"""
import argparse
from pathlib import Path
import sys
import time
import shutil
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,require,sha256,write_json

BASE='sha256:a9d11a98db290bcba5cace16c65d65c7e9068006570092f880d5fd894e739394'


def build(destination):
    destination=Path(destination).resolve()
    require(not destination.exists(),'E_OUTPUT_EXISTS','Use a new build directory')
    destination.mkdir(parents=True);context=destination/'context';context.mkdir()
    for name in ('biopack','task_specs','data_types','taxonomy','tools','extensions','interfaces','examples/fixtures'):
        source=ROOT/name
        for p in source.rglob('*'):
            rel=p.relative_to(ROOT)
            if not p.is_file() or any(s in ('__pycache__','_resources') for s in rel.parts):continue
            if p.suffix.lower() not in ('.py','.r','.json','.yaml','.yml','.html','.css','.js','.md','.h5ad','.tsv','.bed'):continue
            target=context/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    base_tag='biopack/airway-base:20261125';tag='biopack/paired-bulk:dev-20261125-'+destination.name
    base=json.loads(process.check_output(['docker','image','inspect',BASE],text=True))[0]
    require(base['Id']==BASE,'E_IMAGE','Unexpected parent image')
    process.run(['docker','tag',BASE,base_tag],check=True)
    dockerfile=f'FROM {base_tag}\nENV BIOPACK_ROOT=/opt/biopack PYTHONPATH=/opt/biopack\nCOPY . /opt/biopack/\n'
    (context/'Dockerfile').write_text(dockerfile,encoding='utf-8')
    files={str(p.relative_to(context)):sha256(p) for p in context.rglob('*') if p.is_file()}
    write_json(destination/'context-files.json',files)
    cmd=['docker','build','--pull=false','--network=none','--progress=plain','-t',tag,str(context)]
    start=time.monotonic()
    with (destination/'build.log').open('w',encoding='utf-8') as log:
        result=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=600)
    receipt={'status':'passed' if result.returncode==0 else 'failed','command':cmd,'returncode':result.returncode,'elapsed_seconds':time.monotonic()-start,'parent_image_id':BASE,'context_manifest_sha256':sha256(destination/'context-files.json'),'source_kind':'Developer-authored fixed adapters; scientific environment reused without dependency install','model_calls':0,'sif':{'status':'not_run'},'runtime_validation':{'docker':'not_run','apptainer':'not_run','singularity':'not_run'}}
    if result.returncode==0:
        info=json.loads(process.check_output(['docker','image','inspect',tag],text=True))[0]
        receipt.update(image_id=info['Id'],tag=tag,size_bytes=info['Size'],inspect=info)
    write_json(destination/'receipt.json',receipt)
    return {k:v for k,v in receipt.items() if k!='inspect'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();print(json.dumps(build(a.output),indent=2))
