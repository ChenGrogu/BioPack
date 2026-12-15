"""Attach a dependency-free target-machine launcher and verified file inventory."""
import shutil
from pathlib import Path
from biopack.common import ROOT,read_json,write_json,sha256,require

def prepare_delivery(bundle_path):
    path=Path(bundle_path).resolve(); root=path.parent; bundle=read_json(path)
    files=[]
    if (root/'interface.json').is_file():
        files.append({'role':'interface','path':'interface.json','sha256':sha256(root/'interface.json')})
    if (root/'software-inventory.json').is_file():
        files.append({'role':'software_inventory','path':'software-inventory.json','sha256':sha256(root/'software-inventory.json')})
    for name,role in [('execution-plan.json','contract_plan'),('input-preflight.json','input_preflight')]:
        if (root/name).is_file():files.append({'role':role,'path':name,'sha256':sha256(root/name)})
    for kind in ('docker_archive','sif','Dockerfile','Apptainer.def','build-context.zip'):
        artifact=bundle['artifacts'].get(kind,{})
        if artifact.get('path') and artifact.get('sha256'):
            p=(root/artifact['path']).resolve()
            require(p.is_relative_to(root) and sha256(p)==artifact['sha256'],'E_CHECKSUM','Delivery artifact checksum mismatch')
            files.append({'role':kind,'path':artifact['path'],'sha256':artifact['sha256'],'size_bytes':p.stat().st_size})
    for asset in bundle['assets']:
        p=(root/'assets'/asset['filename']).resolve()
        require(p.is_relative_to(root/'assets') and sha256(p)==asset['sha256'],'E_CHECKSUM','Delivery asset checksum mismatch')
        files.append({'role':'asset','path':p.relative_to(root).as_posix(),'sha256':sha256(p),'size_bytes':p.stat().st_size})
    shutil.copyfile(ROOT/'biopack/standalone.py',root/'run.py')
    files.append({'role':'launcher','path':'run.py','sha256':sha256(root/'run.py')})
    from biopack.usage_docs import prepare_usage
    for name in prepare_usage(root,bundle):
        files.append({'role':'usage_documentation','path':name,'sha256':sha256(root/name)})
    from biopack.conversion.delivery import attach
    for name in attach(root):
        files.append({'role':'data_conversion','path':name,'sha256':sha256(root/name)})
    guide=f'''# Offline method bundle

Contract: `{bundle['contract_id']}`
Original entrypoint: `{bundle['tool']['original_entrypoint']}`
Adapter: fixed in the packaged image; generation and manual interventions are recorded in bundle.json. No model call occurs during analysis.

Copy bundle.json, run.py, image.docker.tar and/or image.sif, and assets/ together.
If supplied, interface.json contains the frozen public input, parameter and output schemas.
The target needs Python 3.11+ standard library and the selected container runtime;
the launcher needs no pip install, model credentials or network.

```bash
python3 run.py --request /data/job.json --output /results/method --runtime docker
python3 run.py --request /data/job.json --output /results/method-sif --runtime apptainer
python3 run.py --request /data/job.json --output /results/method-ce --runtime singularity
```

The exact same request works for implementations of this exact contract when its
scientific prerequisites hold. Paths are resolved relative to the request file.
Source/input data files are not implicitly included. Output directories must be empty.
INPUT_OUTPUT.md explains data roles and includes Docker/SIF/Slurm examples;
input-output-specification.json contains the complete public schemas and checks.
run-slurm.sh is an editable site submission template, not an HPC validation receipt.
Native SIF execution uses network namespace and resource flags; a target cluster
must permit these. Runtime restrictions cause a reported failure, never silent removal.

See bundle.json for separately recorded build, interface, fidelity and runtime
states. A passing small-data execution does not imply full-scale performance,
new biological validity, or support for all functions of the source repository.
'''
    if bundle.get('image_format')=='sif':
        guide='\n'.join(l for l in guide.replace('image.docker.tar and/or image.sif','image.sif').splitlines() if '--runtime docker' not in l)
    elif bundle.get('image_format')=='docker':
        guide='\n'.join(l for l in guide.replace('image.docker.tar and/or image.sif','image.docker.tar').splitlines() if '--runtime apptainer' not in l and '--runtime singularity' not in l and not l.startswith(('run-slurm.sh','Native SIF','must permit these')))
    if bundle.get('image_format') in ('docker','sif'):
        guide=guide.replace('Docker/SIF/Slurm examples', 'execution examples')
    if 'build-context.zip' in bundle['artifacts']:
        guide+='\n\nTo rebuild, extract build-context.zip and follow BUILD.txt in that directory.\n'
    (root/'README.md').write_text(guide,encoding='utf-8')
    files.append({'role':'usage_documentation','path':'README.md','sha256':sha256(root/'README.md')})
    result={'status':'passed','bundle_sha256':sha256(path),'files':files,'offline_inventory_scope':'image and declared assets; test inputs supplied separately','launcher_validation':'see acceptance evidence'}
    write_json(root/'delivery.json',result); return result
