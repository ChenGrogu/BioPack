"""Portable method-set TAR: each actual image once, per-method files and instructions."""
import io
import json
from pathlib import Path,PurePosixPath
import tarfile
import uuid
from biopack.common import ROOT,require,read_json,write_json,sha256
from biopack.interfaces.snapshot import delivered_snapshot
from biopack.usage_docs import SLURM


def export_study(studies,key):
    study=studies.get(key)
    require(study.get('build_jobs') and study['status']!='building','E_BENCHMARK_EXPORT','Wait for packaging to finish or cancel it before exporting')
    rows=study.get('deliveries',[])
    require(rows,'E_BENCHMARK_EXPORT','No accepted method deliveries are available; failures remain in the task records')
    folder=studies.folder(key)/'exports'/uuid.uuid4().hex;folder.mkdir(parents=True)
    target=folder/'method-set.tar';manifest={'version':'1.0.0','study_id':key,'title':study['title'],
        'contract_id':study['interface']['contract_id'],'interface_sha256':study['interface']['sha256'],
        'methods':study['methods'],'jobs':study['jobs'],'deliveries':[], 'images':[], 'files':[],
        'fidelity':'See each original validation record; common-interface execution does not establish scientific ranking',
        'scope':'Only accepted deliveries are included. Omitted/failed requested methods remain listed. Shared image bytes stored once as TAR hard links.'}
    image_files={};member_names=set();readmes=[]
    def safe_name(name):
        p=PurePosixPath(name);require(not p.is_absolute() and '..' not in p.parts and '\\' not in name,'E_PATH','Unsafe export member')
        require(name not in member_names,'E_EXPORT','Duplicate export member');member_names.add(name)
    with tarfile.open(target,'w') as archive:
        def text(name,value):
            safe_name(name);data=value.encode('utf-8');info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o644;archive.addfile(info,io.BytesIO(data))
            import hashlib
            manifest['files'].append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'kind':'file'})
        def file(name,path,checksum=None):
            safe_name(name);actual=sha256(path);require(checksum is None or actual==checksum,'E_CHECKSUM','Delivery changed before export')
            archive.add(path,arcname=name,recursive=False);manifest['files'].append({'path':name,'sha256':actual,'kind':'file'})
        for row in rows:
            path=(studies.store.root/row['bundle']).resolve();base=path.parent
            require(path.is_relative_to(studies.store.root) and sha256(path)==row['bundle_sha256'],'E_CHECKSUM','Selected bundle changed')
            bundle=read_json(path);prefix='methods/'+row['entry_id'];file(prefix+'/bundle.json',path,row['bundle_sha256'])
            launcher=(base/'run.py').resolve();require(launcher.is_relative_to(base) and launcher.is_file(),'E_EXPORT','Accepted bundle lacks an independent launcher');file(prefix+'/run.py',launcher)
            spec=delivered_snapshot(path);text(prefix+'/input-output-specification.json',json.dumps(spec,indent=2,ensure_ascii=False)+'\n')
            usage=(base/'INPUT_OUTPUT.md').resolve()
            if usage.is_file():
                require(usage.is_relative_to(base),'E_PATH','Usage document escapes original delivery');file(prefix+'/INPUT_OUTPUT.md',usage)
            text(prefix+'/run-slurm.sh',SLURM)
            for asset in bundle.get('assets',[]):
                origin=(base/'assets'/asset['filename']).resolve()
                require(origin.is_relative_to((base/'assets').resolve()),'E_PATH','Asset escapes delivery')
                file(prefix+'/assets/'+asset['filename'],origin,asset['sha256'])
            available=[]
            for kind in ('docker_archive','sif'):
                a=bundle.get('artifacts',{}).get(kind,{})
                if a.get('status')!='passed' or not a.get('path') or not a.get('sha256'):continue
                origin=(base/a['path']).resolve();require(origin.is_relative_to(base),'E_PATH','Image escapes original delivery')
                signature=a['sha256'];ext='.sif' if kind=='sif' else '.docker.tar'
                if signature not in image_files:
                    name='images/'+signature+ext;file(name,origin,signature);image_files[signature]=name
                    manifest['images'].append({'image_id':bundle['image_id'],'kind':kind,'path':name,'sha256':signature})
                link=prefix+'/'+a['path'];safe_name(link);info=tarfile.TarInfo(link);info.type=tarfile.LNKTYPE;info.linkname=image_files[signature];info.mode=0o644;archive.addfile(info)
                manifest['files'].append({'path':link,'sha256':signature,'kind':'hardlink','target':info.linkname});available.append(kind)
            record={**row,'bundle':prefix+'/bundle.json','runtimes_with_exported_artifacts':available};manifest['deliveries'].append(record)
            method_names=', '.join(m['name'] for m in study['methods'] if m['method_id'] in row['method_ids']) or row['tool_id']
            instructions=f'''# {method_names}

Implementation: {row['tool_id']}
Original entrypoint: {bundle['tool'].get('original_entrypoint','See bundle.json')}
Common interface: {row['contract_id']}
Image ID: {row['image_id']}
Delivery origin: {row['delivery_origin']}

See INPUT_OUTPUT.md (when present) for readable data roles and interface usage.
See bundle.json for pinned sources, assets, installed versions and separate build,
execution, runtime and fidelity records. See input-output-specification.json for
the exact input roles, matrix meanings, IDs, parameters and output fields.
See method-set.json current_job_validation for checks on this job's inputs.
For reused bundles, the unchanged bundle.json retains the original validation;
reuse is not a new build or a new original-method comparison.

Run from the extracted archive root (Python 3.11+, no BioPack or model needed):

```bash
python3 {prefix}/run.py --bundle {prefix}/bundle.json --request /data/job.json --output /results/{row['entry_id']}-docker --runtime docker
python3 {prefix}/run.py --bundle {prefix}/bundle.json --request /data/job.json --output /results/{row['entry_id']}-sif --runtime singularity
sbatch --cpus-per-task=4 --mem=8G --time=01:00:00 {prefix}/run-slurm.sh {prefix}/bundle.json /data/job.json /results/{row['entry_id']}-slurm singularity
```

Use only a runtime whose image artifact is listed as available in method-set.json.
Slurm is a site-editable template; it is not a tested HPC result. Keep the same
request/input bytes for every method and use distinct output folders. No implicit
normalization, ID merging or scientific relabelling is performed by the launcher.
'''
            text(prefix+'/README.md',instructions);readmes.append('- '+method_names+': '+prefix+'/README.md')
        inputroot=studies.folder(key)/'validation-inputs'
        for p in sorted(inputroot.rglob('*')):
            if p.is_file():file('validation-inputs/'+p.relative_to(inputroot).as_posix(),p)
        text('README.md','# Benchmark method environment set\n\n'+study['title']+'\n\nExtract with `tar -xf method-set.tar`. Images are stored once; TAR hard links make them available to each unchanged per-method bundle. All linked paths remain inside this archive.\n\n'+ '\n'.join(readmes)+'\n\nRead method-set.json for every requested method, failed jobs and actual deliveries. A source match does not prove that a whole package or paper was reproduced. Missing methods are not silently removed from the record. Reused environments and model/developer interventions retain their original provenance.\n')
        text('method-set.json',json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
    write_json(folder/'receipt.json',{'status':'passed','archive_sha256':sha256(target),'size_bytes':target.stat().st_size,
        'requested_methods':len(study['methods']),'accepted_deliveries':len(rows),'unique_oci_image_ids':len({r['image_id'] for r in rows}),
        'artifact_count':len(image_files),'fidelity':'not_evaluated_by_export'})
    return target
