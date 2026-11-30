from pathlib import Path
import shutil,subprocess,json,time
from biopack.common import read_json,write_json,sha256
root=Path(__file__).resolve().parents[2]
folder=root/'artifacts'/(__import__('sys').argv[1] if len(__import__('sys').argv)>1 else 'irena-runtime-02');folder.mkdir(exist_ok=False)
context=folder/'context';context.mkdir()
for directory in ('biopack','task_specs','data_types','taxonomy','tools','extensions'):
    shutil.copytree(root/directory,context/directory,ignore=shutil.ignore_patterns('__pycache__','_resources','*.pyc'))
for name in ('pyproject.toml','setup.py','requirements.lock'):shutil.copyfile(root/name,context/name)
shutil.copytree(root/'examples/fixtures',context/'examples/fixtures')
shutil.copytree(root/'examples/irena',context/'examples/irena')
if (root/'tools/irena-capabilities.json').exists():
    registry=read_json(context/'tools/registry.json')
    additions=read_json(root/'tools/irena-capabilities.json')['tools']
    registry['tools']=[t for t in registry['tools'] if t['tool_id'] not in {a['tool_id'] for a in additions}]+additions
    write_json(context/'tools/registry.json',registry)
(context/'docs').mkdir();shutil.copyfile(root/'docs/output-semantics.md',context/'docs/output-semantics.md')
(context/'runtimes').mkdir();shutil.copyfile(root/'runtimes/Dockerfile',context/'runtimes/Dockerfile')
upstream=root/'artifacts/irena-source-follow-check/paper0_repo_8569577d/checkout'
for directory in ('R','data'):shutil.copytree(upstream/directory,context/'upstream'/directory)
for name in ('DESCRIPTION','NAMESPACE','README.md'):shutil.copyfile(upstream/name,context/'upstream'/name)
(context/'assets').mkdir();shutil.copyfile(root/'artifacts/irena-rna-only-plan/real-input/chr20.fa',context/'assets/chr20.fa')
image=json.loads(subprocess.check_output(['docker','image','inspect','biopack/irena-rna-compatible:development'],text=True))[0]
tag='biopack/frozen-irena-env:'+image['Id'].split(':')[-1][:16]
subprocess.run(['docker','tag',image['Id'],tag],check=True)
(context/'Dockerfile').write_text(f'''FROM {tag}
USER 0
WORKDIR /opt/biopack
COPY biopack ./biopack
COPY task_specs ./task_specs
COPY data_types ./data_types
COPY taxonomy ./taxonomy
COPY tools ./tools
COPY extensions ./extensions
COPY examples ./examples
COPY docs ./docs
COPY runtimes ./runtimes
COPY pyproject.toml setup.py requirements.lock ./
COPY upstream /opt/irena/source
COPY assets /opt/irena/assets
RUN pip install --no-deps --no-build-isolation . && Rscript -e 'Rsamtools::indexFa("/opt/irena/assets/chr20.fa")'
ENV BIOPACK_ROOT=/opt/biopack HOME=/work TMPDIR=/work
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["biotool"]
''',encoding='utf-8')
start=time.monotonic()
with (folder/'build.log').open('w') as log:p=subprocess.run(['docker','build','-t','biopack/irena-workflow:development',str(context)],stdout=log,stderr=subprocess.STDOUT)
result={'status':'passed' if p.returncode==0 else 'failed','base_image_id':image['Id'],'elapsed_seconds':time.monotonic()-start,'human_interventions':['Developer-authored fixed adapters and scientific mode contracts; not an automatic unseen-method success'],'source_commit':'7441264a37676f6e3e2eb34f6e2419e4eb1007a5','source_files':{q.relative_to(context/'upstream').as_posix():sha256(q) for q in (context/'upstream').rglob('*') if q.is_file()},'assets':{q.name:sha256(q) for q in (context/'assets').glob('*')},'analysis':'not_run','sif':'not_run'}
if p.returncode==0:
    image=json.loads(subprocess.check_output(['docker','image','inspect','biopack/irena-workflow:development'],text=True))[0];result.update(image_id=image['Id'],image_size_bytes=image['Size'])
write_json(folder/'build.json',result);print({k:v for k,v in result.items() if k not in ('source_files','assets')})
