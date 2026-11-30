from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from collections import defaultdict
from biopack.common import ROOT,read_json,write_json,tools_registry,sha256

def main():
    validations={t['tool_id']:{'contract_id':t['contract_id'],'adapter_status':'implemented','image_build':'not_run','docker':'not_run','apptainer':'not_run','singularity':'not_run','evidence':[]} for t in tools_registry()}
    for path in sorted((ROOT/'artifacts/runs').glob('*/evidence.json')):
        for r in read_json(path):
            v=validations[r['tool']]
            v[r['runtime']]=r['status']
            if r.get('image_id'): v['image_build']='passed'
            v['evidence'].append({'path':r['output'],'status':r['status'],'runtime':r['runtime'],'data_kind':r['data_kind'],'image_id':r.get('image_id')})
    write_json(ROOT/'artifacts/tool-validation.json',validations)
    files=[]
    for folder in ['biopack','agent','task_specs','data_types','taxonomy','tools','evaluation']:
        for p in sorted((ROOT/folder).rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.R','.json','.yaml'):
                files.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)})
    write_json(ROOT/'artifacts/source-manifest.json',{'snapshot':'delivery-development-v0.1.0','holdout_freeze':False,'files':files})
    data=read_json(ROOT/'examples/data/real/data-provenance.json')
    write_json(ROOT/'artifacts/data-download-attempts.json',{'prior_fetch_summary':data,'resolved_scrna':read_json(ROOT/'examples/data/real/scrna-data-provenance.json'),'signac_fixture':read_json(ROOT/'examples/data/signac/data-provenance.json'),'note':'Prior failure records preserved; see resolved_scrna for the successful replacement source'})
if __name__=='__main__': main()
