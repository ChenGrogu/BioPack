"""Package source files at a frozen Hub revision while keeping model weights separate."""
import json
from pathlib import Path,PurePosixPath
import re
import tarfile
import time
import httpx
from .catalogue import fetch,python_metadata
from .oci import digest,write_json


def software_files(metadata,package):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',package):raise ValueError('Invalid Python package directory')
    selected=[];assets=[]
    for item in metadata.get('siblings',[]):
        name=item['rfilename'];path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name:raise ValueError('Unsafe Hub path')
        if path.suffix.lower() in ('.bin','.pt','.pth','.safetensors','.ckpt'):
            assets.append(name);continue
        if name in ('setup.py','setup.cfg','pyproject.toml','requirements.txt','README.md','MANIFEST.in','LICENSE','LICENSE.txt') or (
                path.parts[0]==package and path.suffix.lower() in ('.py','.json','.pkl','.txt','.yaml','.yml','.csv')):
            selected.append(name)
    return sorted(selected),sorted(assets)


def resolve(row,metadata_file,folder,package):
    folder=Path(folder);folder.mkdir(parents=True)
    model=json.loads(Path(metadata_file).read_text(encoding='utf8'));repository=model['id'];commit=model['sha']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository) or not re.fullmatch('[a-f0-9]{40}',commit):
        raise ValueError('Hub source must have an explicit repository and full commit')
    report={'method_id':row['method_id'],'name':row['method_name'],'catalogue_record':row,'status':'resolving',
        'started':time.time(),'evidence':[{'path':str(metadata_file),'sha256':digest(metadata_file)}],
        'source_repository':'https://huggingface.co/'+repository,'commit':commit,'installer':'python_huggingface',
        'installation':'not_run','scientific_analysis':'not_run','standard_interface':'not_run'}
    write_json(folder/'resolution.json',report)
    try:
        names,assets=software_files(model,package);files={};source=folder/'source';source.mkdir()
        with httpx.Client(timeout=60) as client:
            for name in names:
                target=source/name;target.parent.mkdir(parents=True,exist_ok=True)
                response,evidence=fetch(client,f'https://huggingface.co/{repository}/resolve/{commit}/{name}',target.parent,target.name)
                report['evidence'].append(evidence)
                if '/' not in name and name in ('setup.py','setup.cfg','pyproject.toml','requirements.txt'):files[name]=response.text
        metadata=python_metadata(files)
        if not metadata or metadata['name'].lower()!=package.lower():raise ValueError('Hub package metadata does not match selected software')
        archive=folder/'source.tar.gz'
        with tarfile.open(archive,'x:gz') as tar:
            for name in names:tar.add(source/name,arcname='source/'+name,recursive=False)
        report.update(status='source_recipe_pending',package=metadata['name'],selected_version=metadata.get('version'),
            requires_python=metadata.get('requires_python'),requirements=metadata.get('requirements'),
            source_archive=str(archive),source_archive_sha256=digest(archive),
            license=model.get('cardData',{}).get('license'),
            source_archive_policy='Unmodified package code and bundled gene dictionaries only; all model weight files excluded',
            assets=[{'path':name,'url':f'https://huggingface.co/{repository}/resolve/{commit}/{name}',
                     'status':'not_downloaded','model_revision':commit,'sha256':None} for name in assets])
    except Exception as exc:report.update(status='source_resolution_failed',reason=f'{type(exc).__name__}: {exc}')
    report.update(finished=time.time(),seconds=time.time()-report['started']);write_json(folder/'resolution.json',report)
    return report
