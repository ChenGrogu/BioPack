"""Explicit development restart: preserve old jobs and revalidate cached evidence."""
import copy,hashlib,json,shutil
from pathlib import Path
from biopack.common import read_json,write_json,sha256,require

def reuse_evidence(parent,manifest,folder,frozen):
    parent=Path(parent).resolve();folder=Path(folder).resolve()
    require(parent!=folder and not folder.is_relative_to(parent),'E_RESTART','Restart output must be separate from the parent job')
    previous=read_json(parent/'state.json')
    require(previous['status']!='running','E_RESTART','Cannot reuse a running job')
    require(previous['manifest_sha256']==sha256(manifest),'E_RESTART','Source manifest changed; reclassify it in a fresh job')
    require(previous['frozen_contracts_sha256']==frozen,'E_RESTART','Contract definitions changed; cached classification cannot be reused')
    from biopack.interfaces.registry import active_config
    require(read_json(parent/'interface-configuration.json')==active_config(),'E_RESTART','Interface configuration changed; reclassify in a fresh job')
    report=read_json(parent/'selected-sources.json');classification=read_json(parent/'classification.json')
    for source in report['sources']:
        if source['status']!='resolved':continue
        if source.get('source_dir'):
            root=Path(source['source_dir']).resolve();require(root.is_relative_to(parent/'sources'),'E_RESTART','Source snapshot outside parent job')
            for f in source['files']:
                path=(root/f['path']).resolve();require(path.is_relative_to(root) and path.is_file() and sha256(path)==f['sha256'],'E_RESTART','Source snapshot changed: '+f['path'])
            require(hashlib.sha256(json.dumps(source['files'],sort_keys=True).encode()).hexdigest()==source['snapshot_sha256'],'E_RESTART','Source index checksum changed')
            for e in source.get('evidence',[]):
                path=(root/e['file']).resolve();require(path.is_relative_to(root) and e['text'] in path.read_text(encoding='utf8',errors='replace'),'E_RESTART','Selected evidence does not match source text')
        elif source['kind']=='pdf':
            require(sha256(parent/'sources'/source['source_id']/'paper.pdf')==source['snapshot_sha256'],'E_RESTART','Paper snapshot changed')
            if not source['original'].startswith('https://'):
                require(sha256(Path(manifest).parent/source['original'])==source['snapshot_sha256'],'E_RESTART','Submitted paper file changed')
    shutil.copytree(parent/'sources',folder/'sources')
    for source in report['sources']:
        if source.get('source_dir'):source['source_dir']=str(folder/Path(source['source_dir']).resolve().relative_to(parent))
        write_json(folder/'sources'/source['source_id']/'source.json',source)
    write_json(folder/'sources/sources.json',report);write_json(folder/'selected-sources.json',report)
    write_json(folder/'source-evidence-reuse.json',{'status':'verified','parent':str(parent),'parent_state_sha256':sha256(parent/'state.json'),'source_report_sha256':sha256(parent/'selected-sources.json'),'classification_sha256':sha256(parent/'classification.json'),'classification_origin':'Prior recorded model plan, revalidated by the current controller; no new discovery model call','manual_intervention':'Explicit developer restart after controller repair; not a fresh end-to-end automatic attempt'})
    return report,classification
