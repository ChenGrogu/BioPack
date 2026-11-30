"""Freeze explicit sources, standard requests, references, budgets and code."""
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.validation import validate_inputs


def freeze(manifest,output):
    manifest=Path(manifest);output=Path(output);require(not output.exists(),'E_OUTPUT_EXISTS','Frozen protocol already exists')
    doc=read_json(manifest);files={str(manifest.resolve()):sha256(manifest)}
    for folder in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.R','.json','.yaml','.yml') and '__pycache__' not in p.parts:files[str(p)]=sha256(p)
    for name in ('budget_model.py','experiment_reader.py','experiment_onboarding.py','experiment_supervisor.py','experiment_judge.py','experiment_freeze.py','experiment_storage.py'):
        p=ROOT/'evaluation'/name;files[str(p)]=sha256(p)
    # This is model-visible normative information in every arm. Its version is
    # as consequential as the structural schemas and must not drift mid-trial.
    p=ROOT/'docs/output-semantics.md';files[str(p)]=sha256(p)
    seen=set()
    for c in doc['cases']:
        require(re.fullmatch('[a-z][a-z0-9_]{0,49}',c['id']) and c['id'] not in seen,'E_ID','Invalid/duplicate case ID');seen.add(c['id'])
        require(c['target'].get('python_environment') in ('inherited','isolated') and {k:v for k,v in c['target'].items() if k!='python_environment'}==dict(os='linux',architecture='amd64',device='cpu',offline=True),'E_TARGET','Experimental Python bridge on CPU Linux only')
        require(re.fullmatch('sha256:[a-f0-9]{64}',c['base_image_id']),'E_IMAGE','Pin base image')
        require(len(c['requests'])==len(c['references'])==2 and len(set(c['requests']))==2,'E_PROTOCOL','Two distinct input requests/references required')
        source=Path(c['source_report']);files[str(source)]=sha256(source)
        for s in read_json(source)['sources']:
            require(s['status']=='resolved','E_SOURCE','Source unresolved before trial')
            if s.get('source_dir'):
                for f in s['files']:
                    p=Path(s['source_dir'])/f['path'];require(sha256(p)==f['sha256'],'E_FROZEN','Source file changed');files[str(p)]=f['sha256']
        digests=[]
        for request in c['requests']:
            p=Path(request);files[str(p)]=sha256(p);req=read_json(p);require(req['contract_id']==c['contract_id'],'E_CONTRACT','Case/request mismatch')
            _,data=validate_inputs(req,p.parent);del data
            identity={}
            for role,d in req['inputs'].items():
                q=(p.parent/d['path']).resolve();require(sha256(q)==d['sha256'],'E_CHECKSUM','Input changed');files[str(q)]=d['sha256'];identity[role]=d['sha256']
            digests.append(identity)
        require(digests[0]!=digests[1],'E_PROTOCOL','Two path names are not two distinct datasets')
        for ref in c['references']:
            require(ref['files'],'E_REFERENCE','Reference results must exist before model generation')
            for path,expected in ref['files'].items():require(sha256(path)==expected,'E_REFERENCE','Original result changed');files[path]=expected
        for path in c['comparator'].get('files',[]):files[path]=sha256(path)
    doc.update(files=files,manifest_sha256=sha256(manifest),lock_version='1.0.0',no_hidden_references_in_generation=True)
    write_json(output,doc);return {'status':'passed','lock':str(output),'sha256':sha256(output),'cases':len(doc['cases'])}


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(freeze(a.manifest,a.output))
