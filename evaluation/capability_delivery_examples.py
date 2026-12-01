"""Select examples by interface identity inside a shared environment bundle."""
from pathlib import Path
import json

def read(path):return json.loads(Path(path).read_text(encoding='utf8'))

def compatible_examples(bundle_path):
    path=Path(bundle_path);cid=read(path)['contract_id'];accepted=[];rejected=[]
    candidates=sorted(set(path.parent.glob('examples/**/request.json'))|set(path.parent.glob('validation-inputs/**/request.json')))
    for request in candidates:
        actual=read(request).get('contract_id')
        if actual==cid:accepted.append(request)
        else:rejected.append(dict(path=str(request),reason='different_interface',expected=cid,actual=actual))
    return accepted,rejected

def interface_definition(bundle_path):
    path=Path(bundle_path);cid=read(path)['contract_id']
    candidates=[p for p in sorted(path.parent.glob('*interface.json')) if read(p).get('contract_id')==cid]
    if len(candidates)!=1:raise ValueError('Expected exactly one matching interface definition: '+cid)
    return candidates[0]
