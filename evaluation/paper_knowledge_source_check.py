"""Compare installed upstream method code to pinned official source files."""
import json,subprocess
from pathlib import Path
from biopack.common import read_json,write_json,sha256

def check(trial,receipt='upstream-source-check-after-host-repair.json'):
    folder=Path(trial);report=read_json(folder/'selected-sources.json');records=[]
    target=folder/receipt
    if target.exists():raise ValueError('Preserve the existing source audit; choose a new receipt name')
    files=['scanpy/preprocessing/_qc.py','scanpy/preprocessing/_normalization.py','scanpy/preprocessing/_simple.py']
    code='import importlib.metadata as m,hashlib,json; d=m.distribution("scanpy"); files='+repr(files)+'; print(json.dumps({p:hashlib.sha256(d.locate_file(p).read_bytes()).hexdigest() for p in files}))'
    for path in sorted(folder.glob('methods/*/bundle.json')):
        b=read_json(path);snapshots=b['tool']['source']['source_ids'];source=next(s for s in report['sources'] if s['source_id'] in snapshots and s.get('knowledge_match',{}).get('method_name')=='Scanpy')
        r=subprocess.run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python',b['image_id'],'-c',code],text=True,capture_output=True,timeout=60)
        item={'bundle':str(path),'image_id':b['image_id'],'commit':source['commit'],'status':'failed'}
        if r.returncode==0:
            installed=json.loads(r.stdout);checks=[{'file':f,'source_sha256':sha256(Path(source['source_dir'])/f),'installed_sha256':installed[f]} for f in files]
            item.update(files=checks,status='passed' if all(x['source_sha256']==x['installed_sha256'] for x in checks) else 'failed')
        else:item['error']=r.stderr
        records.append(item)
    write_json(target,records);print([(r['status'],r['commit']) for r in records]);return records

if __name__=='__main__':
    import sys
    check(sys.argv[1])
