import copy
import os
from pathlib import Path
from biopack.common import ROOT,read_json,write_json,require

def register_bundle(bundle_path):
    path=Path(bundle_path).resolve(); bundle=read_json(path)
    require(bundle['validation']['interface_and_execution']=='passed','E_TOOL','Cannot register an untested generated capability')
    record=copy.deepcopy(bundle['tool']); record['bundle']=str(path); record['validation']=bundle['validation']
    require(record['tool_id'] not in {t['tool_id'] for t in read_json(ROOT/'tools/registry.json')['tools']},'E_TOOL','Cannot overwrite a built-in tool')
    sidecar=Path(os.environ.get('BIOPACK_BUNDLE_REGISTRY',Path.home()/'.biopack/bundles.json'))
    # Reject invalid environment metadata before changing the current method.
    from biopack.packaging.environments import index_bundle
    index_bundle(path)
    prior=read_json(sidecar) if sidecar.exists() else {'tools':[]}
    # Preserve earlier immutable deliveries; the tools list remains the CLI's current default.
    history=prior.get('history',[])+prior['tools']+[record]
    prior['history']=list({t['bundle']:t for t in history if t.get('bundle')}.values())
    prior['tools']=[t for t in prior['tools'] if t['tool_id']!=record['tool_id']]+[record]
    write_json(sidecar,prior)
    return {'status':'passed','tool_id':record['tool_id'],'contract_id':record['contract_id'],'registry':str(sidecar),'bundle':str(path)}
