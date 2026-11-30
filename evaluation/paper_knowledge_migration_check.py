"""Verify prior delivered archives after the reversible host-storage relocation."""
from pathlib import Path
from biopack.common import read_json,write_json,sha256

if __name__=='__main__':
    roots=[Path('E:/paper2container/artifacts/agent-run-03'),Path('E:/paper2container/artifacts/irena-delivery')]
    rows=[];seen=set()
    manifests=[p for root in roots for p in root.glob('methods/*/bundle.json')]+[roots[1]/'artifacts.json']
    for p in manifests:
        obj=read_json(p);artifacts=obj.get('artifacts',obj)
        for kind in ('docker_archive','sif'):
            entry=artifacts.get(kind,{})
            if not entry.get('sha256') or not entry.get('path'):continue
            path=p.parent/entry['path']
            if str(path) in seen:continue
            seen.add(str(path));actual=sha256(path)
            rows.append({'path':str(path),'expected_sha256':entry['sha256'],'actual_sha256':actual,'status':'passed' if actual==entry['sha256'] else 'failed'})
            write_json('D:/BioPack/paper-knowledge-20261124/migration-archive-check.json',{'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','checks':rows,'complete':False})
    result={'status':'passed' if rows and all(r['status']=='passed' for r in rows) else 'failed','checks':rows,'complete':True}
    write_json('D:/BioPack/paper-knowledge-20261124/migration-archive-check.json',result);print({'status':result['status'],'archives':len(rows)})
