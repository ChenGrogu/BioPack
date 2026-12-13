"""Separate model/reference index. Catalogue mentions are not downloaded assets."""
import json
from pathlib import Path
from .install import selected_sources
from .oci import digest, write_json
from .runtime_assets import resources


def _identities(path, manifest, checksum, sources):
    """Associate only a declared identity or a checksum-pinned source link."""
    linked=[]
    for source in sources.values():
        value=source.get('runtime_asset_manifest')
        if not value or Path(value).resolve()!=path.resolve():continue
        if source.get('runtime_asset_manifest_sha256')!=checksum:
            raise ValueError('Source references a different asset manifest checksum')
        if manifest.get('source_commit') and manifest['source_commit']!=source.get('commit'):
            raise ValueError('Asset source commit conflicts with the linked method')
        if not source.get('name') or not source.get('selected_version'):
            raise ValueError('Linked method has no software identity or version')
        linked.append({'software':source['name'],'version':source['selected_version'],
            'identity_source':'checksum_pinned_method_record','method_id':source['method_id'],
            'source_record':source.get('resolution_file'),'source_record_sha256':source.get('resolution_sha256')})
    software=manifest.get('software');version=manifest.get('software_version')
    if software is not None or version is not None:
        if not isinstance(software,str) or not software.strip() or not isinstance(version,str) or not version.strip():
            raise ValueError('Asset software identity requires both name and version')
        if linked and not any(v['software'].casefold()==software.casefold() and v['version']==version for v in linked):
            raise ValueError('Declared asset identity conflicts with the linked method')
        if not linked:linked.append({'software':software,'version':version,'identity_source':'asset_manifest_declaration'})
    return linked


def index(root):
    root=Path(root);catalogue=json.loads((root/'catalogue.json').read_text(encoding='utf8'));sources=selected_sources(root)
    rows=[]
    for method in catalogue['methods']:
        source=sources.get(method['method_id'],{})
        foundation=method.get('category')=='细胞基础模型'
        if not foundation and not method.get('assets') and not source.get('assets'):continue
        rows.append({'method_id':method['method_id'],'method':method['method_name'],'foundation_model':foundation,
            'software_version':source.get('selected_version'),'source_commit':source.get('commit'),
            'catalogue_asset_description':method.get('assets'),'candidate_locations':source.get('assets',[]),
            'official_documentation':method.get('official_docs_url'),'source_repository':method.get('code_url'),
            'gpu_requirement':method.get('gpu_requirement'),'status':'not_downloaded',
            'required_next':'Select the documented checkpoint/reference, pin its revision, record license and SHA256, verify compatibility with the software and requested workflow.'})
    report={'catalogue_sha256':digest(root/'catalogue.json'),'assets_are_separate_from_images':True,
        'records':rows,'foundation_models_included':sum(r['foundation_model'] for r in rows),
        'note':'Missing assets do not prevent source installation; prediction/analysis is not passed until required assets are present and verified.'}
    local=[]
    for path in sorted((root/'assets').glob('*/asset-manifest.json')):
        item={'manifest':str(path),'checksum_validation':'not_run','status':'not_run'}
        try:
            checksum=digest(path);manifest=json.loads(path.read_text(encoding='utf8'))
            if not isinstance(manifest,dict):raise ValueError('Asset manifest must be an object')
            item['manifest_sha256']=checksum
            identities=_identities(path,manifest,checksum,sources)
            item['identities']=identities
            item['redistribution_license']=manifest.get('redistribution_license','not_collected')
            # Reuse the execution-side checks; do not follow arbitrary paths,
            # accept empty manifests, or silently skip a changed resource.
            verified=resources({'runtime_asset_manifest':str(path),'runtime_asset_manifest_sha256':checksum},root/'assets')
            item.update(checksum_validation='passed',files=len(verified),bytes=sum(v['bytes'] for v in verified),
                        status='available_locally' if identities else 'unmatched_manifest')
            if len(identities)==1:
                item.update(software=identities[0]['software'],version=identities[0]['version'])
            for identity in identities:
                for row in rows:
                    if row['method'].casefold()==identity['software'].casefold() and row['software_version']==identity['version']:
                        row.update(status='available_locally',local_manifest=str(path),identity_source=identity['identity_source'],
                                   analysis_with_image=manifest.get('analysis_with_new_image','not_run'))
        except (ValueError,KeyError,TypeError,OSError) as exc:
            item.update(status='failed',reason=f'{type(exc).__name__}: {exc}')
            if item.get('identities'):
                item['checksum_validation']='failed'
                for identity in item['identities']:
                    for row in rows:
                        if row['method'].casefold()==identity['software'].casefold() and row['software_version']==identity['version']:
                            # Another complete asset set can remain available;
                            # this failed manifest is always retained below.
                            if row['status']!='available_locally':row.update(status='checksum_failed',local_manifest=str(path))
        local.append(item)
    report['local_assets']=local
    write_json(root/'assets/index.json',report);return report
