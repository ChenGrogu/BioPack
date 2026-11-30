"""Resolve a CPU-only MultiVI environment without touching the controller."""
from pathlib import Path
import json
import sys
import time
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');dest=study/'multivi-environment-build-02';dest.mkdir(exist_ok=False);ctx=dest/'context';ctx.mkdir()
    metadata=json.load(urllib.request.urlopen('https://pypi.org/pypi/scvi-tools/1.4.2/json',timeout=60));write_json(dest/'scvi-tools-pypi-1.4.2.json',metadata)
    packages=read_json(study/'multivi-environment-review-01/base-packages.json')
    keep={'torch','numpy','scipy','anndata','pandas','scanpy','scikit-learn'}
    (ctx/'constraints.txt').write_text('\n'.join(x['name']+'=='+x['version'] for x in packages if x['name'].lower() in keep)+'\n')
    base='biopack/formal-tangram-base:20261125';base_id='sha256:7065fb4da3a2d948911d5c6a4238ac6abf4acec12c11008c8f5ce605a02b8941';tag='biopack/formal-multivi-environment:20261125-a02'
    (ctx/'inventory_probe.py').write_text("import json, importlib.metadata as m, torch, scvi\nfrom pathlib import Path\nassert torch.version.cuda is None\np={d.metadata['Name']:d.version for d in m.distributions()}\nassert not any(k.lower().startswith('nvidia-') for k in p)\nPath('/opt/multivi-environment.json').write_text(json.dumps(dict(python_packages=p,torch_cuda=torch.version.cuda,scvi_tools=scvi.__version__),indent=2))\n")
    (ctx/'Dockerfile').write_text('FROM '+base+'\nUSER root\nCOPY constraints.txt inventory_probe.py /opt/\nRUN python -m pip install --no-cache-dir --report /opt/multivi-install-report.json -c /opt/constraints.txt scvi-tools==1.4.2 scikit-misc==0.5.2 muon==0.1.7\nRUN python /opt/inventory_probe.py\nUSER 65532:65532\n')
    write_json(dest/'context-manifest.json',{p.name:sha256(p) for p in ctx.iterdir()});row=dict(status='started',stage='environment_only',source_image_id=base_id,scientific_analysis='not_run',model_calls=0);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base_id,base],check=True);cmd=['docker','build','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=1800)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','See dependency log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0];row.update(status='passed',image_id=info['Id'],image_tag=tag,image_size_bytes=info['Size'])
            for name in ('multivi-environment.json','multivi-install-report.json'):
                data=json.loads(process.check_output(['docker','run','--rm','--network','none','--entrypoint','cat',info['Id'],'/opt/'+name],text=True));write_json(dest/name,data)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
