"""Source inspection without importing or executing repository code.

Evidence is local line-numbered text + SHA256, never repository instructions.
Only reviewed semantic signatures are matched; other findings remain proposals.
"""
from pathlib import Path
import ast
import hashlib
import re
import urllib.request
import yaml
from biopack.common import ROOT,catalog,tools_registry,write_json,sha256,require

def classify(sources,output):
    sources=Path(sources).resolve(); output=Path(output).resolve(); output.mkdir(parents=True,exist_ok=True)
    data=yaml.safe_load(sources.read_text(encoding='utf-8'))
    require(isinstance(data,dict) and isinstance(data.get('sources'),list),'E_SOURCE','sources must be a list')
    results=[]
    signatures={}
    for tool in tools_registry():
        for entry in tool['original_entrypoint'].split(';'):
            if tool['package']!='biopack': signatures.setdefault(entry,[]).append(tool)
    for i,source in enumerate(data['sources']):
        record={'source_id':source.get('id',f'source{i}'),'requested_version':source.get('version'),'relationships':source.get('relationships',[]),'capabilities':[],'paper_claims':[],'status':'unknown_task','missing':[]}
        location=source.get('path',source.get('url'))
        require(isinstance(location,str),'E_SOURCE','Each source needs path or url')
        if location.startswith(('http://','https://')):
            try:
                # Never execute downloads; limit text retrieval and time.
                with urllib.request.urlopen(location,timeout=20) as response: content=response.read(2_000_001)
                require(len(content)<=2_000_000,'E_SOURCE','Source exceeds 2MB text budget; use pinned local checkout')
                destination=output/f'source-{i}.txt'; destination.write_bytes(content)
                files=[destination]; record['url']=location
                record['missing'].append('URL snapshot is not a pinned executable repository checkout')
            except Exception as exc:
                record.update(status='unknown_task',missing=[str(exc)]); results.append(record); continue
        else:
            path=(sources.parent/location).resolve()
            files=[path] if path.is_file() else sorted(p for p in path.rglob('*') if p.is_file() and p.suffix in ('.py','.md','.toml','.R','.yaml','.yml') and not any(x in p.parts for x in ('.git','.venv','node_modules')) and not p.is_symlink())[:1000]
            record['path']=str(path)
        snapshots=[]; texts=[]; entries=[]
        for path in files:
            if path.stat().st_size>2_000_000: continue
            text=path.read_text(encoding='utf-8',errors='replace'); texts.append(text)
            snapshots.append({'path':str(path),'sha256':sha256(path)})
            if path.suffix=='.py':
                try:
                    tree=ast.parse(text)
                    aliases={}
                    for node in ast.walk(tree):
                        if isinstance(node,ast.Import):
                            for alias in node.names: aliases[alias.asname or alias.name]=alias.name
                        if isinstance(node,ast.ImportFrom):
                            for alias in node.names: aliases[alias.asname or alias.name]=(node.module or '')+'.'+alias.name
                    for node in ast.walk(tree):
                        if isinstance(node,ast.Call):
                            entry=ast.unparse(node.func); head=entry.split('.')[0]
                            resolved=aliases.get(head,head)+entry[len(head):]
                            entries.append((resolved,str(path),node.lineno,ast.get_source_segment(text,node)))
                except SyntaxError: record['missing'].append(f'Python parse failure: {path}')
        record['source_snapshot']=snapshots
        record['snapshot_sha256']=hashlib.sha256(''.join(x['sha256'] for x in snapshots).encode()).hexdigest()
        # A reviewed manifest states semantics; AST proves presence of an entry, not runtime success.
        manifest=source.get('capability_hints',[])
        for j,(entry,file,line,code) in enumerate(entries):
            candidates=signatures.get(entry,[])
            if not candidates: continue
            matched=[]; conflicts=[]
            for tool in candidates:
                hints=[h for h in manifest if h.get('entrypoint')==entry and h.get('contract_id')==tool['contract_id']]
                if hints and hints[0].get('input_semantics_verified') is True: matched.append(tool)
                else: conflicts.append('API entry exists; modality, scale, units, assets and core output need semantic evidence review')
            cap={'capability_id':f"{record['source_id']}:{j}",'entrypoint':entry,'evidence':[{'file':file,'line':line,'code':code}],'task_candidates':sorted({t['contract_id'].split('/')[0] for t in candidates}),'profile_candidates':sorted({t['contract_id'] for t in candidates}),'contract_id':matched[0]['contract_id'] if len(matched)==1 else None,'status':'matched_reviewed_hint' if len(matched)==1 else 'ambiguous_profile','conflicts':conflicts,'missing_assets':[],'adapter':matched[0]['adapter'] if len(matched)==1 else None,'validation':'not_run','semantic_evidence_origin':'caller_reviewed_hint' if matched else 'not_verified'}
            record['capabilities'].append(cap)
        joined='\n'.join(texts).lower()
        record['candidate_tasks']=[s['contract_id'] for s in catalog() if s['task_id'].replace('_',' ') in joined]
        if record['capabilities']: record['status']='capabilities_discovered'
        elif any(x in joined for x in ('metagenom','genome assembly','gwas','proteomic','metabolomic')):
            record['status']='out_of_scope' if not any(x in joined for x in ('scrna','scatac','rna-seq','rna_seq','atac-seq')) else 'unknown_task'
            record['missing'].append('Scope assessment is text-based candidate evidence, not verified absence of RNA/ATAC capabilities')
        else: record['missing'].append('No reviewed callable signature; manual/LLM evidence extraction required before adapter generation')
        results.append(record)
    report={'classifier_version':'0.1.0','mode':'conservative_ast_and_reviewed_signatures','catalogue_sha256':sha256(ROOT/'taxonomy/index.json'),'sources':results,'model_calls':0,'model_cost':None,'limitations':['No general scientific semantic inference from arbitrary paper prose','Text-only URL snapshots cannot prove executable repository capabilities','Reviewed hints are human evidence, not autonomous success']}
    write_json(output/'classification.json',report); return report
