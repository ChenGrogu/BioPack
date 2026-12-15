"""Read-only scientific classification plus separately persisted personal organization."""
import hashlib
import json
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator
from biopack.common import ROOT, BioPackError, contract, read_json, sha256, tools_registry
from biopack.interfaces.registry import interface_scope


class Organization(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str = Field(default='', max_length=100)
    collection: str = Field(default='', max_length=60)
    tags: list[str] = Field(default_factory=list, max_length=12)
    notes: str = Field(default='', max_length=2000)
    favorite: bool = False
    archived: bool = False

    @field_validator('title', 'collection', 'notes')
    @classmethod
    def trim(cls, value):
        return value.strip()

    @field_validator('tags')
    @classmethod
    def clean_tags(cls, values):
        result=[]
        for value in values:
            value=value.strip()
            if not value or len(value)>40:
                raise ValueError('Tags must contain 1–40 characters')
            if value.casefold() not in {v.casefold() for v in result}:
                result.append(value)
        return result


def entry_id(bundle):
    identity=[bundle['tool']['tool_id'], bundle['contract_id'], bundle['image_id'], bundle.get('generation',{}).get('adapter_sha256')]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:24]


def contained(root, path):
    path=Path(path).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file():
        raise ValueError('Bundle file escapes its delivery directory or is missing')
    return path


def examples(path, bundle):
    """Only bundle-local requests actually accepted by this image, or trusted catalogue fixtures."""
    root=path.parent
    accepted=set(bundle.get('validation',{}).get('request_hashes',[]))
    found=[]
    candidates = sorted((root/'validation-inputs').glob('*.json'))
    # Portable deliveries keep each accepted request next to its own inputs.
    candidates.extend(sorted((root/'examples').glob('*/request.json')))
    seen = set()
    for candidate in candidates:
        try:
            candidate=contained(root,candidate)
            digest=sha256(candidate)
            if digest not in accepted or digest in seen:continue
            req=read_json(candidate)
            if req.get('contract_id')!=bundle['contract_id']:continue
            files=[candidate]
            for descriptor in req['inputs'].values():
                for key in ('path','index'):
                    if key in descriptor:files.append(contained(root,candidate.parent/descriptor[key]))
            found.append({'path':candidate,'files':files,'source':'bundle_validation','data_kind':bundle['validation'].get('data_kind','see_provenance')})
            seen.add(digest)
        except (OSError,ValueError,KeyError,TypeError):continue
    if found:return found
    with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
        try:spec=contract(bundle['contract_id'])
        except (ValueError,KeyError,BioPackError):return []
        return [{'path':ROOT/e['path'],'files':[],'source':'catalogue','data_kind':'see_provenance'} for e in spec.get('examples',[]) if e.get('expected')=='passed' and e.get('kind')!='executable_content_example' and (ROOT/e['path']).is_file()]


def attached_validation(path, bundle):
    """A supplemental receipt must bind this exact bundle and checksum its evidence."""
    validation=dict(bundle['validation']); scope={}
    # Descriptive scope is not a supplemental acceptance verdict.
    declared=bundle.get('runtime_scope')
    if isinstance(declared,str) and declared.strip():scope['运行环境（交付声明）']=declared[:2000]
    receipt_path=path.parent/'evidence/library-validation.json'
    if receipt_path.is_file():
        try:
            receipt=read_json(contained(path.parent,receipt_path))
            if receipt.get('version')!='1.0.0' or receipt['bundle_sha256']!=sha256(path) or receipt['image_id']!=bundle['image_id'] or receipt['contract_id']!=bundle['contract_id']:
                raise ValueError('Supplement does not bind this bundle')
            for check in receipt['checks']:
                target=contained(path.parent,path.parent/check['evidence'])
                if sha256(target)!=check['sha256']:raise ValueError('Evidence changed')
                if check['kind'] not in ('docker','apptainer','singularity','scientific_fidelity') or check['status'] not in ('passed','failed','blocked','not_run'):
                    raise ValueError('Invalid validation check')
            for check in receipt['checks']:
                validation[check['kind']]=check['status'];scope[check['kind']]=check['scope']
        except (OSError,KeyError,ValueError,TypeError):
            scope['warning']='附加验证记录不完整或校验值不匹配，显示原始构建状态。'
    return validation,scope


def inventory(store):
    records=[t for t in tools_registry() if t.get('bundle')]
    sidecar=Path(os.environ.get('BIOPACK_BUNDLE_REGISTRY',Path.home()/'.biopack/bundles.json'))
    if sidecar.is_file():records+=read_json(sidecar).get('history',[])
    paths={str(Path(t['bundle']).resolve()):None for t in records}
    # Recover successful older deliveries which predate version-preserving registration.
    for path in (store.root/'jobs').glob('*/output/methods/*/bundle.json'):
        if path.resolve().is_relative_to(store.root):paths[str(path.resolve())]=path.parents[3].name
    result={}
    metadata=store.library_metadata()
    for raw_path,job_id in paths.items():
        path=Path(raw_path)
        try:
            bundle=read_json(path)
            if bundle.get('validation',{}).get('interface_and_execution')!='passed' or not bundle.get('image_id'):continue
            tool=bundle['tool'];key=entry_id(bundle)
            frozen=path.parent/'interface.json'
            if frozen.is_file():spec=read_json(contained(path.parent,frozen))
            else:
                with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):spec=contract(bundle['contract_id'])
            if spec['contract_id']!=bundle['contract_id']:continue
            name=spec.get('name',{});task_name=name.get('zh') or name.get('en') if isinstance(name,dict) else name
            snapshots=tool.get('source',{}).get('snapshots',[])
            repository=next((s for s in snapshots if str(s.get('original','')).startswith('https://github.com/')),None)
            source=tool.get('source',{})
            if repository is None and str(source.get('url','')).startswith('https://github.com/'):
                repository={'original':source['url'],'commit':source.get('version')}
            method_name=repository['original'].rstrip('/').split('/')[-1].removesuffix('.git') if repository else tool['tool_id'].replace('_',' ')
            validation,scope=attached_validation(path,bundle)
            sample=examples(path,bundle)
            sif=bundle.get('artifacts',{}).get('sif',{})
            row={'entry_id':key,'tool_id':tool['tool_id'],'contract_id':bundle['contract_id'],'version':tool.get('version','unknown'),
                 'task_id':spec.get('task_id',bundle['contract_id'].split('/')[0]),'task_name':task_name or spec.get('task_id'),
                 'domains':spec.get('domains',[]),'profile_id':spec.get('profile_id'),'lifecycle':spec.get('lifecycle','draft'),
                 'default_title':method_name,'image_id':bundle['image_id'],'source_commit':repository.get('commit') if repository else None,
                 'validation':validation,'validation_scope':scope,'image_format':bundle.get('image_format','both'),'has_sif':sif.get('status')=='passed' and (path.parent/sif.get('path','image.sif')).is_file(),
                 'data_kind':bundle['validation'].get('data_kind','see_provenance'),'generation':bundle.get('generation',{}),
                 'example_available':bool(sample),'example_source':sample[0]['source'] if sample else None,
                 'created':path.stat().st_mtime,'job_id':job_id,'organization':metadata.get(key,Organization().model_dump()),
                 '_bundle_path':str(path)}
            if key not in result or row['created']>result[key]['created']:result[key]=row
            elif job_id:result[key]['job_id']=job_id
        except (OSError,ValueError,KeyError,TypeError,BioPackError):continue
    rows=sorted(result.values(),key=lambda r:r['created'],reverse=True)
    for row in rows:row['version_count']=sum(r['tool_id']==row['tool_id'] for r in rows)
    return rows


def select(store, entry=None, tool=None):
    rows=inventory(store)
    if entry:return next((r for r in rows if r['entry_id']==entry),None)
    return next((r for r in rows if r['tool_id']==tool),None)


def public(row):
    from biopack.advisor.vector_index import digest
    from biopack.interfaces.snapshot import delivered_snapshot, snapshot, check_validation_compatibility

    result={k:v for k,v in row.items() if not k.startswith('_')}
    # The picker must use the same expanded delivery as Benchmarks.prepare.
    # Unavailable definitions disable comparisons, not ordinary library access.
    result.update(frozen_definition_sha256=None,benchmark_compatible=False)
    try:
        path=Path(row['_bundle_path'])
        spec=delivered_snapshot(path)
        result['frozen_definition_sha256']=digest(spec)
        bundle=read_json(path)
        with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
            current=snapshot(row['contract_id'])
        check_validation_compatibility(spec,current)
        result['benchmark_compatible']=all(bool(spec['validators'].get(k)) for k in ('input','output'))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,BioPackError):
        pass
    return result
